"""Exercise every technical position locally. This command has no live mode."""

import argparse
from collections import Counter
from dataclasses import replace

from scripts.validate_benchmark import DEFAULT_OUTPUT, FROZEN_V1, read, validate_complete
from src.all_in.clients import DecisionClient, MockClient, Settings


def run(run_id="offline-sol-v1", **paths):
    entries = validate_complete()
    fake = MockClient()
    # Exercise the reservation check with a fictional limit. Mock usage is zero.
    settings = replace(Settings.load(), spending_limit_usd="1.00")
    outcomes = Counter()
    with DecisionClient(fake, run_id=run_id, settings=settings,
                        suite_digest=FROZEN_V1, **paths) as client:
        for entry in entries:
            result = client.decide(read(DEFAULT_OUTPUT / entry["file"]),
                                   decision_id=entry["id"], case_id=entry["id"])
            outcomes[result["status"]] += 1
        print(f"Offline only. {len(entries)} positions, {fake.calls} new mock calls, "
              f"{len(entries) - fake.calls} reused. Outcomes: {dict(outcomes)}")
        print(f"Paid calls: 0. Log: {client.log.path}")
    return outcomes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default="offline-sol-v1")
    if run(parser.parse_args().run_id)["valid"] != 100:
        raise SystemExit(1)
