"""Local fixtures only. The default action is deliberately mechanical."""

import json

from .budget import Usage
from .openai_client import Reply


class MockClient:
    mode = "mock"

    def __init__(self, replies=None):
        self.replies = None if replies is None else iter(replies)
        self.calls = 0

    def send(self, payload: dict, timeout: int) -> Reply:
        self.calls += 1
        if self.replies is not None:
            return next(self.replies)
        legal = json.loads(payload["input"])["legal_actions"]
        action = "check" if "check" in legal["available"] else "call"
        return Reply(json.dumps({"action": action}), Usage(0, 0))
