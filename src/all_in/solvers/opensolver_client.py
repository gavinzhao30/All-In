"""Local OpenSolver UPI transport. Each context owns one bounded process."""

import ctypes
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[3]
CONFIG = ROOT / "configs/opensolver.json"


def settings():
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def executable():
    if os.getenv("OPENSOLVER_EXE"):
        return Path(os.environ["OPENSOLVER_EXE"]).resolve()
    local = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
    for root in (local, Path.home() / "AppData/Local"):
        path = root / "Programs/OpenSolver/solver.exe"
        if path.is_file():
            return path
    raise FileNotFoundError("Install OpenSolver or set OPENSOLVER_EXE to the solver binary.")


def checksum(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _windows_metrics(proc):
    """Read process-lifetime counters before releasing the Windows process handle."""
    class Memory(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint32), ("faults", ctypes.c_uint32),
                    ("peak", ctypes.c_size_t), ("rest", ctypes.c_size_t * 7)]

    handle = ctypes.c_void_p(int(proc._handle))
    memory = Memory()
    memory.size = ctypes.sizeof(memory)
    times = (ctypes.c_uint64 * 4)()
    if not ctypes.windll.psapi.GetProcessMemoryInfo(handle, ctypes.byref(memory), memory.size):
        raise ctypes.WinError()
    if not ctypes.windll.kernel32.GetProcessTimes(handle, *[ctypes.byref(times, n * 8) for n in range(4)]):
        raise ctypes.WinError()
    return (times[2] + times[3]) / 10_000_000, memory.peak


class SolverError(RuntimeError):
    pass


class OpenSolverClient:
    """A fresh solver per tree. Use only trusted, locally generated commands."""

    def __init__(self, path, timeout=180, progress=None):
        self.path = path
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("Expected a positive timeout.")
        self.timeout = timeout
        self.commands = []
        self.metrics = {}
        self.progress = progress

    def __enter__(self):
        self.start = time.perf_counter()
        self.errors = tempfile.TemporaryFile()
        try:
            self.proc = subprocess.Popen(
                [str(self.path)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=self.errors, text=True, encoding="utf-8", errors="replace",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except BaseException:
            self.errors.close()
            raise
        self.expired = False
        self.timer = threading.Timer(self.timeout, self._expire)
        self.timer.start()
        return self

    def _expire(self):
        self.expired = True
        self.proc.kill()

    def __exit__(self, typ, value, tb):
        try:
            if typ is not None:
                self.proc.kill()
            try:
                self.proc.communicate(None if typ else "exit\n", timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.communicate()
                raise TimeoutError("OpenSolver did not shut down cleanly.")
            elapsed = time.perf_counter() - self.start
            self.timer.cancel()
            if self.expired:
                raise TimeoutError(f"OpenSolver exceeded {self.timeout} seconds.")
            if typ is None:
                if self.proc.returncode:
                    raise SolverError(f"OpenSolver exited with code {self.proc.returncode}")
                self.metrics["wall_seconds"] = elapsed
                if os.name == "nt":
                    cpu, peak = _windows_metrics(self.proc)
                    self.metrics.update(cpu_seconds=cpu, mean_cores=cpu / elapsed,
                                        peak_mib=peak / (1024 ** 2))
        finally:
            self.timer.cancel()
            self.timer.join()
            self.errors.close()

    def ask(self, command):
        if not command or len(command.splitlines()) != 1 or "\r" in command or "\n" in command:
            raise ValueError("Expected a single UPI command.")
        self.commands.append(command)
        # Solver progress can span many UPI messages. A separate echo delimits
        # the entire command, including asynchronous output from wait_for_solver.
        self.proc.stdin.write(command + "\necho __ALLIN_END__\n")
        self.proc.stdin.flush()
        lines = []
        for line in self.proc.stdout:
            line = line.strip()
            if line == "__ALLIN_END__":
                return lines
            if line.startswith("ERROR"):
                raise SolverError(f"{command[:70]}: {line}")
            if self.progress and line.startswith("Exploitable for:"):
                self.progress(line)
            if line:
                lines.append(line)
        self.errors.seek(0)
        raise SolverError(f"Unexpected solver exit on {command[:70]}: "
                          + self.errors.read(500).decode(errors="replace"))

    def verify(self, config):
        if "is_ready ok!" not in self.ask("is_ready"):
            raise SolverError("Readiness check failed")
        if self.ask("show_version") != [config["version"]]:
            raise SolverError("Wrong OpenSolver version")
        self.ask(f"set_threads {config['threads']}")

    def estimate(self, commands):
        """Estimate the full tree before the final allocation."""
        if commands[-1] not in ("build_tree", "add_all_flops"):
            raise SolverError("Missing build command.")
        for cmd in commands[:-1]:
            self.ask(cmd)
        if commands[-1] == "add_all_flops":
            reply = self.ask("estimate_tree")
            prefix = "estimated tree size:"
        else:
            reply = self.ask("estimate_schematic_tree")
            prefix = "estimated tree size (v4_small):"
        rows = [int(s.split()[-2]) for s in reply if s.startswith(prefix)]
        if len(rows) != 1 or rows[0] < 0:
            raise SolverError(f"Unexpected memory estimate: {reply}")
        self.metrics["estimate_mib"] = rows[0]
        return rows[0]

    def prepare(self, commands, limit_mib):
        required = self.estimate(commands)
        if required > limit_mib:
            raise SolverError(f"Tree estimate {required} MiB exceeds {limit_mib} MiB budget.")
        self.ask(commands[-1])

    def solve(self, commands, target, limit_mib=8192):
        self.prepare(commands, limit_mib)
        self.ask(f"set_accuracy {target:.9g}")
        self.ask("set_info_freq auto")
        self.ask(f"go {max(1, int(self.timeout * 0.9))} seconds")
        self.ask("wait_for_solver")
        result = {}
        for line in self.ask("calc_results"):
            k, _, v = line.partition(":")
            if k in ("EV OOP", "EV IP", "Exploitable for"):
                result[k] = float(v)
        if len(result) != 3 or not all(map(math.isfinite, result.values())):
            raise SolverError("Missing or invalid convergence measurements.")
        if not 0 <= result["Exploitable for"] <= target + 0.0005:
            raise SolverError(f"Unconverged tree at target {target}: {result}")
        return result


def preflop_script(path, config):
    """Get legal preflop lines/weighted boards, then add our chip-legal lookahead."""
    from .tree import lines

    pf, bb = config["preflop"], config["big_blind"]
    args = [sys.executable, str(path.parent / "tools/preflop.py"), "script",
            "--solver", str(path), "--stack", str(config["stack"] / bb),
            "--chips-per-bb", str(bb), "--flops", str(pf["flops"]),
            "--depth", "none", "--allin-threshold", "100", "--iso", pf["iso_bb"],
            "--open", pf["open_bb"], "--3bet", pf["three_bet"],
            "--4bet", pf["four_bet"], "--5bet", pf["five_bet"],
            "--memory", str(config["memory_gib"])]
    run = subprocess.run(args, capture_output=True, text=True, timeout=90)
    if run.returncode or not run.stdout.rstrip().endswith("add_all_flops"):
        raise SolverError(f"Preflop setup failed: {run.stderr[-600:]}")
    if checksum(path.parent / "flops" / f"wsolver_{pf['flops']}.txt") != config["subset_sha256"]:
        raise SolverError("Unexpected weighted flop file.")
    # Upstream percentages can produce sub-minimum bets in limped pots.
    # Inject legal lines before the engine materializes each schematic tree.
    out = []
    for cmd in run.stdout.splitlines():
        if cmd.startswith("set_pot "):
            _, oop, ip, _ = cmd.split()
        if cmd.startswith("add_schematic_tree "):
            if oop != ip:
                raise SolverError("Unequal investments at preflop exit.")
            paid = int(oop)
            out.extend(lines(config, 2 * paid, config["stack"], "flop", pf["depth"], paid))
        out.append(cmd)
    if sum(c.startswith("add_to_subset ") for c in out) != pf["flops"]:
        raise SolverError("Unexpected flop count.")
    return out
