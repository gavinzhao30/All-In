"""Single-attempt Responses API transport. No automatic retries or redirects."""

import http.client
import json
import os
from dataclasses import dataclass, replace
from urllib.parse import urlsplit

from .budget import Usage


@dataclass(frozen=True)
class Reply:
    text: str | None
    usage: Usage | None
    status: str = "completed"
    response_id: str | None = None
    model: str | None = None


def _usage(data):
    if not isinstance(data, dict):
        return None
    try:
        return Usage(
            data["input_tokens"], data["output_tokens"],
            (data.get("input_tokens_details") or {}).get("cached_tokens", 0),
            (data.get("output_tokens_details") or {}).get("reasoning_tokens", 0),
        )
    except (KeyError, ValueError, AttributeError):
        return None


def _decode(data: dict) -> Reply:
    parts = []
    status = "completed" if data.get("status") == "completed" else "incomplete"
    for item in data.get("output", []):
        if item.get("type") == "reasoning":
            continue
        if item.get("type") != "message" or item.get("role") != "assistant":
            status = "unexpected_output"
            continue
        for part in item["content"]:
            if part["type"] == "output_text":
                parts.append(part["text"])
            elif part["type"] == "refusal":
                parts.append(part["refusal"])
                status = "refusal"
            else:
                status = "unexpected_output"
    if status == "completed" and len(parts) != 1:
        status = "unexpected_output"
    return Reply("".join(parts), _usage(data.get("usage")), status,
                 data.get("id"), data.get("model"))


class OpenAIClient:
    mode = "live"

    def __init__(self, *, proxy_url=None):
        self._key = os.environ.get("OPENAI_API_KEY", "").strip()
        if not self._key or not self._key.isascii() or not self._key.isprintable():
            raise ValueError("Set OPENAI_API_KEY locally before a live run.")
        self._proxy = None
        if proxy_url:
            proxy = urlsplit(proxy_url)
            if (proxy.scheme != "http" or not proxy.hostname or proxy.username is not None
                    or proxy.path not in ("", "/") or proxy.query or proxy.fragment):
                raise ValueError("Expected a system HTTP proxy address without credentials.")
            self._proxy = (proxy.hostname, proxy.port or 80)

    def _connection(self, timeout):
        if self._proxy:
            # CONNECT first. The API key goes inside TLS to the fixed OpenAI host.
            connection = http.client.HTTPSConnection(*self._proxy, timeout=timeout)
            connection.set_tunnel("api.openai.com", 443)
        else:
            connection = http.client.HTTPSConnection("api.openai.com", timeout=timeout)
        return connection

    def has_access(self, model):
        """Check the configured account and model before retrying a denied request."""
        connection = self._connection(15)
        try:
            connection.request("GET", "/v1/models/" + model,
                               headers={"Authorization": f"Bearer {self._key}"})
            response = connection.getresponse()
            return response.status == 200 and json.loads(response.read()).get("id") == model
        except (OSError, http.client.HTTPException, ValueError, AttributeError):
            return False
        finally:
            connection.close()

    def send(self, payload: dict, timeout: int) -> Reply:
        connection = self._connection(timeout)
        try:
            connection.request(
                "POST", "/v1/responses", body=json.dumps(payload).encode("utf-8"),
                headers={"Authorization": f"Bearer {self._key}", "Content-Type": "application/json"},
            )
            response = connection.getresponse()
            # Do not log headers, error bodies or transport exceptions.
            if response.status == 429:
                return Reply(None, None, "rate_limited")
            if response.status not in (200, 400):
                return Reply(None, None, f"http_{response.status}")
            data = json.loads(response.read())
            if response.status == 400:
                code = (data.get("error") or {}).get("code")
                return Reply(None, None, "context_overflow" if code == "context_length_exceeded"
                             else "http_400")
            reply = _decode(data)
            # Never persist a credential, even if an upstream error echoes it.
            def safe(value):
                return value.replace(self._key, "[REDACTED]") if isinstance(value, str) else None

            return replace(reply, text=safe(reply.text), response_id=safe(reply.response_id),
                           model=safe(reply.model))
        except TimeoutError:
            return Reply(None, None, "timeout")
        except (OSError, http.client.HTTPException):
            return Reply(None, None, "network_error")
        except (ValueError, TypeError, KeyError, AttributeError):
            return Reply(None, None, "invalid_envelope")
        finally:
            connection.close()
