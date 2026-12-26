# Using the OpenAI decision client

The [decision client](../src/all_in/clients/decision.py) takes one [player-visible turn](turn-input.md), asks for one action and checks the reply. PokerKit or a later match runner applies the action. A benchmark scorer evaluates the result separately. The client never chooses a replacement move.

## Run the local test

Follow the [quick start](../README.md#quick-start). In the project’s Python environment, run these commands from the repository root.

```sh
python -m scripts.run_offline_decisions
python -m scripts.run_offline_decisions
```

The first invocation validates the frozen [100-position index](../benchmarks/v1/benchmark-manifest.json) and makes 100 mock decisions. The second reads the same log and makes zero new decisions. The command has no live option, even when a key is present. To start a separate offline run, add `--run-id offline-second`.

The [stand-in](../src/all_in/clients/mock_client.py) checks if possible and otherwise calls. It reports zero usage and the runner supplies a simulated $1 limit to exercise the reservation check. The limit has no effect on a live run.

## Try a custom raise

This example uses [PF-001](../benchmarks/v1/preflop/PF-001.json). The player has posted 5 chips, so raising to 37 adds 32. The mock reply has zero billed tokens.

```python
from dataclasses import replace
from pathlib import Path
from scripts.validate_history import parse_json
from src.all_in.clients import DecisionClient, MockClient, Settings
from src.all_in.clients.budget import Usage
from src.all_in.clients.openai_client import Reply

turn = parse_json(Path("benchmarks/v1/preflop/PF-001.json").read_text(encoding="utf-8"))
fake = MockClient([Reply('{"action":"raise","amount":37}', Usage(0, 0))])
settings = replace(Settings.load(), spending_limit_usd="1.00")
with DecisionClient(fake, run_id="offline-raise", settings=settings) as client:
    result = client.decide(turn, decision_id="PF-001", case_id="PF-001")
    assert result["status"] == "valid"
    assert result["chips_added"] == 32
    print(result["action"])
```

Only use a decision with `status == "valid"`. Its `action` is the complete [response object](action-response.md). For matches, supply a `match_id` and a unique decision ID per turn, such as `session-A-hand-3-turn-2`. The hand number comes from the turn. Keep these identifiers stable across restarts.

## What reaches the model

The [instructions](../prompts/poker_decision_v1.txt) specify the goal and response format. The only variable input is the validated turn, including every earlier visible hand. Use [build_turn](../scripts/validate_history.py) when starting from a private replay. Never pass a private log or an answer file.

The validator rejects extra fields and missing history before dispatch. Case IDs, private cards of the opponent, future events, statistics, solver labels and scoring information stay outside the prompt. The client requests plain text so formatting failures remain measurable. It does not repair JSON, round bets, narrow the available sizes or ask for explanations.

## Settings and live access

[Baseline settings](../configs/openai_baseline.json) pin the documented [GPT-5.4 mini snapshot](https://developers.openai.com/api/docs/models/gpt-5.4-mini) for reproducible, high-volume comparisons. The initial configuration uses low reasoning effort, a 2,048-token output allowance including reasoning, a 400,000-token context window, a 60-second socket timeout and zero retries. The log saves the complete prompt and settings, including prices. Changing either requires a different run ID.

The [live transport](../src/all_in/clients/openai_client.py) sends an HTTPS request to the [OpenAI Responses API](https://developers.openai.com/api/docs/quickstart) using standard service, disabled truncation and `store=false`. It reads `OPENAI_API_KEY` from the calling process when explicitly constructed. The [environment example](../.env.example) contains only a placeholder. Never put a key in prompts, IDs, configuration, logs or Git. No additional API package is required.

**Live spending defaults to $0.** The first real requests belong to [ALLIN-11](https://linear.app/gavin-zhao/issue/ALLIN-11). Verify account access, current rates, credit balance and expiry first. That runner must explicitly supply an `OpenAIClient()` and a positive per-run limit. After ten positions, stop for Gavin’s technical sample-size decision. [ALLIN-88](https://linear.app/gavin-zhao/issue/ALLIN-88) handles the shared allocation across evaluations.

## Context and cost

- Before sending, the client counts the UTF-8 bytes in the prompt and turn plus 256 tokens for framing. It reserves the full output allowance too. This conservative estimate can reject a long history that would fit after tokenization. It never drops a hand.
- The [budget](../src/all_in/clients/budget.py) prices that estimate at uncached rates. The request is blocked if estimated cost plus known charges and outstanding reservations exceeds the run limit. Each retry needs a new reservation.
- With usage available, the client calculates cost using ordinary input, cached input and total output. [Reasoning tokens](https://developers.openai.com/api/docs/guides/reasoning) already count in output. The configured standard USD rates per million tokens are 0.75 for input, 0.075 for cached input and 4.50 for output. Check the [model pricing](https://developers.openai.com/api/docs/models/gpt-5.4-mini) before live use. Account charges can differ from these local estimates.
- With unknown usage, including a timeout, the log records a null cost and keeps the full reservation. Review those requests against provider usage before allocating more credit. The local limit covers a single run and cannot track unrelated account activity.

## Logs and recovery

Each run has an ignored `runs/<run_id>.jsonl` file. Keep it private because it contains game data and model responses. Use one sequential client per run and close it before reading the file. The client locks the journal against a second writer.

| Event | Meaning |
| --- | --- |
| `run` | Mode, settings, exact instructions and optional suite digest |
| `start` | IDs, attempt number, exact input, hash and cost reservation written to disk before sending |
| `result` | Original reply text when available, validation result, accepted action, latency, usage, cost and outstanding reservations |
| `blocked` | Local context or spending check stopped dispatch |

Report the **first attempt** separately even if a later attempt succeeds. Only rate limits can trigger configured retries. Malformed, incomplete, refused or illegal replies remain failures. A future match runner can explicitly request a correction under a separate decision ID while preserving the original record.

Reopen the same run with the identical mode, settings and prompt. Calling `decide` for an existing ID and matching input returns the stored outcome with `reused=True`. A different input or case under that ID fails. A `start` without a result returns `unresolved` and keeps its reservation. Never replay a possibly billed request automatically. If a write was interrupted mid-line, the reader stops. Preserve the file and reconcile it before restarting. Never start a fresh live run just to bypass an uncertain charge.

## Verification

```sh
python -m unittest tests.test_decision_client tests.test_decision_logging tests.test_budget -v
python -m unittest discover -s tests -v
```

The tests replace the HTTPS connection with a local fixture to inspect requests and failure handling. They also exercise the full offline suite, custom amounts, all-ins, context rejection, spending limits, interrupted writes and duplicate prevention. See [full benchmark verification](postflop-benchmark.md#verify-and-reproduce) for PokerKit setup.
