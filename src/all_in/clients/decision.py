"""One model decision with preflight checks, accounting and durable first attempts."""

import hashlib
import json
import time
from copy import deepcopy
from dataclasses import asdict, dataclass
from pathlib import Path

from jsonschema import ValidationError

from scripts.validate_action import chips_added
from scripts.validate_history import parse_json, validate_turn

from .budget import Budget, Usage
from .logging import RunLog, identifier
from .openai_client import Reply


ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG = ROOT / "configs/openai_baseline.json"

# Only identical requests are repeated. Never retry a completed legal decision,
# an unconfirmed in-flight write, a budget block or a permanent access error.
TRANSIENT_ERRORS = frozenset({
    "network_error", "timeout", "rate_limited", "invalid_envelope", "http_408",
    "http_500", "http_502", "http_503", "http_504",
})
RETRYABLE = TRANSIENT_ERRORS | {
    "incomplete", "unexpected_output",
    "invalid_json", "invalid_schema", "unavailable_action", "illegal_amount",
}


@dataclass(frozen=True)
class Settings:
    model: str
    prompt_version: str
    reasoning_effort: str
    max_output_tokens: int
    context_tokens: int
    timeout_seconds: int
    max_retries: int
    retry_delay_seconds: int
    spending_limit_usd: str
    input_per_million_usd: str
    cached_per_million_usd: str
    output_per_million_usd: str

    @classmethod
    def load(cls, path: Path = DEFAULT_CONFIG):
        return cls(**parse_json(path.read_text(encoding="utf-8")))

    def __post_init__(self):
        identifier(self.model)
        identifier(self.prompt_version)
        if self.reasoning_effort not in ("none", "low", "medium", "high", "xhigh"):
            raise ValueError("Unknown reasoning effort.")
        for n in (self.max_output_tokens, self.context_tokens, self.timeout_seconds):
            if type(n) is not int or n <= 0:
                raise ValueError("Token limits and timeouts must be positive integers.")
        if type(self.max_retries) is not int or not 0 <= self.max_retries <= 5:
            raise ValueError("Expected zero to five retries.")
        if type(self.retry_delay_seconds) is not int or self.retry_delay_seconds < 0:
            raise ValueError("Expected a nonnegative retry delay.")


def validate_reply(turn, reply, *, reset_stack=None):
    """Check a live or saved model reply without sending another request."""
    if reply.status != "completed":
        return reply.status, None, None
    if not reply.text:
        return "incomplete", None, None
    try:
        action = parse_json(reply.text)
    except (ValueError, RecursionError):
        return "invalid_json", None, None
    try:
        added = chips_added(turn, action, reset_stack=reset_stack)
    except ValidationError:
        return "invalid_schema", None, None
    except ValueError:
        if action["action"] not in turn["legal_actions"]["available"]:
            return "unavailable_action", None, None
        return "illegal_amount", None, None
    return "valid", action, added


def _payload(settings, prompt, turn):
    # Only the validated player view enters the input. IDs stay in the journal.
    return {
        "model": settings.model, "instructions": prompt,
        "input": json.dumps(turn, sort_keys=True, separators=(",", ":")),
        "reasoning": {"effort": settings.reasoning_effort},
        "max_output_tokens": settings.max_output_tokens,
        "service_tier": "default", "store": False, "truncation": "disabled",
    }


class DecisionClient:
    """Use as a context manager. A decision ID must be unique within its run."""

    def __init__(self, transport, *, run_id: str, settings: Settings | None = None,
                 log_dir: Path = ROOT / "runs", suite_digest: str | None = None,
                 reset_stack: int | None = None):
        self.reset_stack = reset_stack
        self.settings = settings or Settings.load()
        self.budget = Budget(self.settings)
        self.transport = transport
        self.run_id = identifier(run_id)
        prompt_path = ROOT / "prompts" / (self.settings.prompt_version + ".txt")
        self.prompt = prompt_path.read_text(encoding="utf-8").strip()
        if not self.prompt:
            raise ValueError("Empty decision prompt.")
        metadata = {
            "mode": transport.mode, "settings": asdict(self.settings),
            "instructions": self.prompt, "suite_digest": suite_digest,
        }
        if reset_stack is not None:
            metadata["reset_stack"] = reset_stack
        self.log = RunLog(log_dir, self.run_id, metadata, self.budget)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.log.close()

    def decide(self, turn: dict, *, decision_id: str, case_id: str | None = None,
               match_id: str | None = None, technical_retries: int = 0,
               transient_only: bool = False, access_restored: bool = False) -> dict:
        """Retry technical failures with a bounded delay and reuse completed decisions."""
        if self.log.file.closed:
            raise ValueError("This run is closed.")
        if type(technical_retries) is not int or not 0 <= technical_retries <= 5:
            raise ValueError("Expected zero to five technical retries.")
        validate_turn(turn, reset_stack=self.reset_stack)
        payload = _payload(self.settings, self.prompt, turn)
        body = payload["input"].encode("utf-8")
        ids = {
            "run_id": self.run_id, "decision_id": identifier(decision_id),
            "case_id": identifier(case_id) if case_id is not None else None,
            "match_id": identifier(match_id) if match_id is not None else None,
            "hand_number": turn["game"]["hand_number"],
            "input_sha256": hashlib.sha256(body).hexdigest(),
        }
        retryable = TRANSIENT_ERRORS if transient_only else RETRYABLE
        previous = self.log.latest.get(decision_id)
        first = 1
        retry_until = technical_retries
        if previous:
            if any(previous[k] != value for k, value in ids.items()):
                raise ValueError("Decision ID reused with different input or identifiers.")
            # An explicit technical retry policy can recover a recorded error.
            # A start with no result could already have incurred a charge.
            restored = access_restored and previous["status"] == "http_403"
            if (previous["event"] != "result" or (previous["status"] not in retryable and not restored)
                    or not technical_retries):
                return {**deepcopy(previous), "reused": True}
            first = previous["attempt"] + 1
            if previous["status"] in TRANSIENT_ERRORS or restored:
                # A resumed run gets a fresh chance after a prolonged outage.
                retry_until += first - 1
            elif previous["attempt"] > technical_retries:
                return {**deepcopy(previous), "reused": True}

        # Byte-level tokenization cannot produce more text tokens than UTF-8
        # bytes. Allow extra room for message framing and reserve uncached rates.
        input_bound = len(body) + len(self.prompt.encode("utf-8")) + 256
        maximum = self.budget.cost(Usage(input_bound, self.settings.max_output_tokens))
        last = 1 + max(retry_until, self.settings.max_retries)
        for attempt in range(first, last + 1):
            base = {**ids, "attempt": attempt, "input_token_bound": input_bound,
                    "maximum_usd": str(maximum)}
            blocked = None
            if input_bound + self.settings.max_output_tokens > self.settings.context_tokens:
                blocked = "context_overflow"
            elif not self.budget.fits(maximum):
                blocked = "budget_exceeded"
            if blocked:
                entry = {**base, "event": "blocked", "status": blocked, "action": None,
                         "cost_usd": "0", "raw_reply": None, "latency_ms": 0, "usage": None}
                self.log.append(entry)
                return deepcopy(entry)

            if attempt > first:
                time.sleep(self.settings.retry_delay_seconds * 2 ** (attempt - first - 1))
            self.log.append({**base, "event": "start", "status": "unresolved",
                             "action": None, "input": payload["input"]})
            entry = self._request(turn, payload, base)
            self.log.append(entry)
            retry = (entry["status"] in retryable and attempt <= retry_until
                     or entry["status"] == "rate_limited" and attempt <= self.settings.max_retries)
            if not retry:
                return deepcopy(entry)

    def _request(self, turn, payload, base):
        started = time.monotonic()
        try:
            reply = self.transport.send(payload, self.settings.timeout_seconds)
        except TimeoutError:
            reply = Reply(None, None, "timeout")
        except OSError:
            reply = Reply(None, None, "network_error")
        latency = round((time.monotonic() - started) * 1000, 3)
        status, action, added = validate_reply(turn, reply, reset_stack=self.reset_stack)
        cost = self.budget.cost(reply.usage) if reply.usage else None
        return {
            **base, "event": "result", "status": status, "raw_reply": reply.text,
            "action": action, "chips_added": added, "latency_ms": latency,
            "response_id": reply.response_id, "returned_model": reply.model,
            "usage": asdict(reply.usage) if reply.usage else None,
            "cost_usd": str(cost) if cost is not None else None,
            "billing_uncertain": cost is None,
        }
