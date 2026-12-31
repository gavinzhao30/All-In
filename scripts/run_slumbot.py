"""Run the offline example or an explicitly budgeted Slumbot pilot and continuation."""

import argparse
import json
import os
from dataclasses import replace
from pathlib import Path

from src.all_in.clients import MockClient, OpenAIClient, Settings
from src.all_in.clients.budget import dollars
from src.all_in.slumbot import HANDS_PER_SESSION
from src.all_in.slumbot.client import SlumbotClient
from src.all_in.slumbot.runner import TARGET, run


class ExampleServer:
    """Deterministic synthetic deals alternating between both client seats."""

    mode = "mock"

    def request(self, token, increment):
        index, _, stage = (token or "0").partition("-")
        index = int(index) + (increment is None)
        reply = {"client_pos": index % 2, "hole_cards": ["Ac", "Kd"], "board": [],
                 "token": str(index)}
        if index % 2 == 0:
            return {**reply, "action": "f", "winnings": 50}
        if increment is None:
            return {**reply, "action": ""}
        if increment != "c":
            raise ValueError("Expected the offline client's call.")
        if not stage:
            return {**reply, "action": "cb20000", "token": f"{index}-shove"}
        return {**reply, "action": "cb20000c///", "board": ["2s", "3h", "4s", "6c", "9h"],
                "bot_hole_cards": ["Kc", "Qh"], "winnings": 20000}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--limit-usd")
    parser.add_argument("--pilot-sessions", type=int, default=1)
    parser.add_argument("--continue-after-pilot", action="store_true")
    parser.add_argument("--retire-unconfirmed", type=int, metavar="REQUEST_ID",
                        help="Exclude a reviewed, unrecoverable request and open a fresh deal.")
    parser.add_argument("--access-restored", action="store_true",
                        help="Retry a saved 403 once after verifying model access.")
    args = parser.parse_args()
    limit = args.limit_usd or "0"
    if args.live and dollars(limit) <= 0:
        parser.error("Specify a positive --limit-usd for live play.")
    settings = replace(Settings.load(), spending_limit_usd=limit if args.live else "uncapped")
    pilot = args.pilot_sessions * HANDS_PER_SESSION
    stop = pilot if args.live else HANDS_PER_SESSION + 1
    if args.continue_after_pilot:
        saved = json.loads((args.folder / "manifest.json").read_text(encoding="utf-8"))
        if not args.live or saved["completed"] < pilot:
            parser.error("Complete the live pilot before continuing.")
        stop = TARGET
    result = run(args.folder, SlumbotClient() if args.live else ExampleServer(),
                 OpenAIClient(proxy_url=os.getenv("ALLIN_HTTPS_PROXY")) if args.live else MockClient(),
                 settings, access_restored=args.access_restored,
                 retire_unconfirmed=args.retire_unconfirmed,
                 stop_after=stop, pilot_sessions=args.pilot_sessions,
                 progress=lambda stats: print(json.dumps(stats), flush=True))
    print(result["stop_reason"])
    if result["stop_reason"] not in ("complete", "checkpoint"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
