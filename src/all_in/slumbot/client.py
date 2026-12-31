"""Single-attempt Slumbot transport. Only a failed connection is safe to retry."""

import http.client
import json
import time

from scripts.validate_history import parse_json


class SlumbotError(Exception):
    """The server may have accepted the request."""


class NotSent(SlumbotError):
    """No connection was established."""


class SlumbotClient:
    mode = "live"

    def request(self, token, increment):
        if increment is not None and not token:
            raise SlumbotError("missing_token")
        body = {"token": token} if token else {}
        path = "/api/new_hand"
        if increment is not None:
            path = "/api/act"
            body["incr"] = increment
        for attempt in range(3):
            connection = http.client.HTTPSConnection("slumbot.com", timeout=30)
            try:
                try:
                    connection.connect()
                except (OSError, http.client.HTTPException):
                    if attempt == 2:
                        raise NotSent("connection_failed") from None
                    time.sleep(2 ** attempt)
                    continue
                # Give the server time to finish a deal before declaring a wager uncertain.
                if connection.sock is not None:
                    connection.sock.settimeout(120)
                connection.request("POST", path, json.dumps(body), {"Content-Type": "application/json"})
                response = connection.getresponse()
                if response.status != 200:
                    raise SlumbotError(f"slumbot_http_{response.status}")
                return parse_json(response.read().decode("utf-8"))
            except (OSError, http.client.HTTPException, ValueError):
                raise SlumbotError("unconfirmed_response") from None
            finally:
                connection.close()
