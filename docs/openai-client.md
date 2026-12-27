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

[Baseline settings](../configs/openai_baseline.json) select [GPT-6.2 Sol](https://developers.openai.com/api/docs/models/gpt-6.2-sol) (`gpt-6.2-sol`) with **medium** reasoning effort. This is an alias. A future live call can produce different results. The client uses a 2,048-token output allowance including reasoning, a local 922,000-token context limit, a 60-second socket timeout and zero retries. The log saves the complete prompt and settings, including prices. Changing either requires a different run ID.

The [live transport](../src/all_in/clients/openai_client.py) sends an HTTPS request to the [OpenAI Responses API](https://developers.openai.com/api/docs/quickstart) using standard service, disabled truncation and `store=false`. It reads `OPENAI_API_KEY` from the calling process when explicitly constructed. The [environment example](../.env.example) contains only a placeholder. Never put a key in prompts, IDs, configuration, logs or Git. No additional API package is required.

**Live spending defaults to $0.** The technical evaluation uses [GPT-6.2 Sol with medium reasoning](../configs/openai_pilot.json) with `spending_limit_usd` set to `"uncapped"`. Both runners record costs. They have disjoint schedules of ten pilot cases and 90 remaining cases.

## Strategic evaluation

The [strategic run](../reports/openai_strategic_v1.md) uses [Sol with medium reasoning](../configs/openai_strategic_v1.json) and the same player instructions as the technical test. Only the collector's `--live` flag enables API calls. That configuration has no spending cap. The [offline report command](../reports/openai_strategic_v1.md#reproduce-the-results) checks all saved requests and usage records. The [model-independent scorer](strategic-scoring.md) also accepts Qwen decisions.

## Full technical evaluation

The [combined report](../reports/openai_technical_v1.md) and [comparison data](../reports/openai_technical_v1.json) cover all 100 cases in [v1](../benchmarks/v1/benchmark-manifest.json). The [runner](../scripts/run_openai_technical.py) verifies the suite, instructions, configuration and [pilot selection](../benchmarks/pilots/technical_pilot_v1.json). The [scorer](../scripts/score_technical.py) counts one first model reply per ID.

Run a free rehearsal from the repository root. The second invocation should reuse all 100 mock decisions.

```sh
python -m scripts.run_openai_technical
python -m scripts.run_openai_technical
```

The [pilot](../runs/technical-pilot-v1-live.jsonl) and [main](../runs/technical-main-v1-live.jsonl) journals are included in the repository. These commands work offline without an API key.

| Command | Effect |
| --- | --- |
| `python -m scripts.run_openai_technical --check` | Verify the live pilot and identify the 90 remaining IDs. |
| `python -m scripts.run_openai_technical --report` | Recheck saved replies and recompute the combined summary. Requires both complete journals. |
| `python -m scripts.run_openai_technical --report --write-json` | Also regenerate the tracked JSON data. Review any changes before updating the Markdown report. |

**Paid execution.** `python -m scripts.run_openai_technical --live` requires the original live pilot journal and the local API key. It verifies the pilot before dispatch and can only send the complementary 90 positions. It reuses completed IDs from `runs/technical-main-v1-live.jsonl`. Running it again after a transient outage resumes the same schedule. Keep both journals together. A missing main journal would start a fresh 90-position run.

The reader checks each input hash, case ID, model ID, raw reply, validation result, chips added and metered cost. An incomplete run cannot replace the published JSON. Mock and live journals stay separate. The report JSON contains per-position scores. The two journals preserve the exact requests, original replies and usage records for replay.

## Technical pilot

The [pilot section of the combined report](../reports/openai_technical_v1.md#pilot-and-main-run) covers the ten decisions from [ALLIN-11](https://linear.app/gavin-zhao/issue/ALLIN-11). [ALLIN-12](https://linear.app/gavin-zhao/issue/ALLIN-12) reused those ten and added 90.

Run the [pilot](../scripts/run_openai_pilot.py) locally with a mock model. This verifies the suite, prompt and settings and writes a separate offline journal.

```sh
python -m scripts.run_openai_pilot
```

From a clean checkout, recompute the summary without a key or any API calls.

```sh
python -m scripts.run_openai_pilot --report
```

**Paid mode.** Only `--live` sends requests. The runner reuses completed IDs in the checked-in journal. A fresh collection requires a separate working copy with empty pilot and main journals. Verify the account, model rates, available credits and expiry before using it. If a network requires a trusted HTTP proxy, set `ALLIN_HTTPS_PROXY` to its HTTP URL without credentials. The client opens a tunnel and sends the request over TLS to `api.openai.com`.

Both technical runners retry transient connection, timeout, rate-limit and server errors and technical failures such as malformed JSON or illegal bets. They repeat the same input up to three times, waiting 2, 4 and 8 seconds. If a connection outage persists, the runner pauses. Resume with the same journal to retry that position and reuse finished decisions. Permanent access errors require investigation.

Each position has one score. Connection failures never enter the results. The first model reply determines the score even when a later reply corrects an error. The summary lists final outcomes separately and includes the metered cost of all model replies.

## Context and cost

- Before sending, the client counts the UTF-8 bytes in the prompt and turn plus 256 tokens for framing. It reserves the full output allowance too. This conservative estimate can reject a long history that would fit after tokenization. It never drops a hand.
- The [budget](../src/all_in/clients/budget.py) prices that estimate at uncached rates. The request is blocked if estimated cost plus known charges and outstanding reservations exceeds the run limit. Each retry needs a new reservation.
- With usage available, the client calculates cost using ordinary input, cached input and total output. [Reasoning tokens](https://developers.openai.com/api/docs/guides/reasoning) already count in output. The configured standard USD rates per million tokens are 2.00 for input, 0.10 for cached input and 10.00 for output for Sol. Check the [model pricing](https://developers.openai.com/api/docs/models/gpt-6.2-sol) before live use. Account charges can differ from these local estimates.
- With unknown usage, including a timeout, the log records a null cost and keeps the full reservation. Review those requests against provider usage before allocating more credit. The local limit covers a single run and cannot track unrelated account activity.

## Logs and recovery

The client writes `runs/<run_id>.jsonl` by default. Git tracks the two completed technical journals and the frozen strategic evaluation. Other run logs are ignored. Use one sequential client per run and close it before reading the file. The client locks the journal against a second writer.

| Event | Meaning |
| --- | --- |
| `run` | Mode, settings, exact instructions and optional suite digest |
| `start` | IDs, attempt number, exact input, hash and cost reservation written to disk before sending |
| `result` | Original reply text when available, validation result, accepted action, latency, usage, cost and outstanding reservations |
| `blocked` | Local context or spending check stopped dispatch |

The journal keeps raw model replies and private accounting records for recovery. The default client has no automatic retries. Both technical runners set `technical_retries=3` at the decision level. This is independent of the baseline rate-limit setting `max_retries`, which stays at zero. Refusals are final.

Reopen the same run with the identical mode, settings and prompt. Calling `decide` with a completed ID and matching input returns the stored outcome with `reused=True`. A different input or case under that ID fails. A `start` without a result returns `unresolved` and keeps its reservation. If a write was interrupted mid-line, the reader stops. Preserve the file and reconcile it before restarting.

## Verification

```sh
python -m unittest tests.test_openai_pilot tests.test_decision_client tests.test_decision_logging tests.test_budget -v
python -m unittest tests.test_openai_technical tests.test_technical_scoring -v
python -m unittest discover -s tests -v
```

The tests replace the HTTPS connection with a local fixture to inspect requests and failure handling. They also exercise the full offline suite, custom amounts, all-ins, context rejection, spending limits, interrupted writes and duplicate prevention. See [full benchmark verification](postflop-benchmark.md#verify-and-reproduce) for PokerKit setup.
