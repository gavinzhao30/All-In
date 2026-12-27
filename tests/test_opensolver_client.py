"""Transport tests use an isolated fake UPI process. No solver install required."""

import subprocess
import sys
import unittest
from unittest.mock import patch

from src.all_in.solvers.opensolver_client import (
    OpenSolverClient, SolverError, preflop_script, settings,
)


FAKE = """
import sys, time
for raw in sys.stdin:
    cmd = raw.strip()
    if cmd == 'exit':
        break
    if cmd.startswith('echo '):
        print(cmd[5:], flush=True)
    elif cmd == 'is_ready':
        print('is_ready ok!')
    elif cmd == 'show_version':
        print('OpenSolver 0.1.0')
    elif cmd == 'estimate_schematic_tree':
        print('estimated tree size (v4_small): 12 MB')
    elif cmd == 'estimate_tree':
        print('estimated tree size: 22 MB')
    elif cmd == 'calc_results':
        print('EV OOP: 50\\nEV IP: 50\\nExploitable for: 0.4')
    elif cmd == 'bad':
        print('ERROR: fake failure')
    elif cmd == 'stall':
        time.sleep(30)
    elif cmd == 'crash':
        sys.exit(1)
    else:
        print(cmd + ' ok!')
"""


class ClientTests(unittest.TestCase):
    def setUp(self):
        launch = subprocess.Popen
        self.enterContext(patch("subprocess.Popen",
                                side_effect=lambda args, **kw:
                                launch([sys.executable, "-u", "-c", FAKE], **kw)))

    def test_commands_metrics_and_shutdown(self):
        with OpenSolverClient("fake") as client:
            client.verify(settings())
            self.assertEqual(client.solve(["build_tree"], 0.5)["Exploitable for"], 0.4)
            with self.assertRaisesRegex(ValueError, "single"):
                client.ask("test\nexit")
        self.assertIsNotNone(client.proc.poll())
        self.assertGreater(client.metrics["wall_seconds"], 0)
        if sys.platform == "win32":
            self.assertGreater(client.metrics["peak_mib"], 0)
            self.assertGreaterEqual(client.metrics["cpu_seconds"], 0)

    def test_convergence_rejection(self):
        with self.assertRaisesRegex(SolverError, "Unconverged"):
            with OpenSolverClient("fake") as client:
                client.solve(["build_tree"], 0.1)

    def test_crash_error_and_timeout(self):
        for cmd, error in [("bad", SolverError), ("crash", SolverError), ("stall", TimeoutError)]:
            with self.subTest(cmd=cmd), self.assertRaises(error):
                with OpenSolverClient("fake", 0.5 if cmd == "stall" else 10) as client:
                    client.ask(cmd)
            self.assertIsNotNone(client.proc.poll())

    def test_memory_check_runs_before_allocation(self):
        for build in ("build_tree", "add_all_flops"):
            with OpenSolverClient("fake") as client:
                with self.assertRaisesRegex(SolverError, "exceeds"):
                    client.solve([build], 0.5, 10)
                self.assertNotIn(build, client.commands)

    def test_memory_estimate_failure_aborts_preflop(self):
        from pathlib import Path
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 1, "", "memory limit")):
            with self.assertRaisesRegex(SolverError, "memory limit"):
                preflop_script(Path("solver.exe"), settings())
