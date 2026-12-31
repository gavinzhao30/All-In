# Slumbot competitive evaluation v1

Measure net big blinds won per 100 hands against hosted Slumbot. GPT-6.2 Sol (medium reasoning) and Qwen use the [same rules](../configs/slumbot_v1.json), [decision instructions](../prompts/poker_decision_v1.txt), history policy and scoring method. Slumbot assigns seats and deals independent cards. Report actual seat counts for each model. The public interface provides no documented seed for paired replay.

## Game and session rules

| Setting | Protocol |
| --- | --- |
| Game | Heads-up no-limit Texas Hold’em cash, expected zero rake |
| Blinds | 50 / 100 chips, so 100 chips = 1 BB |
| Starting stacks | Both players reset to 20,000 chips (200 BB) **before every deal** |
| Session | 50 completed hands with one model and full raw history |
| Locked target | 5,000 completed hands (100 sessions of 50 hands) |
| Report | BB/100, 95% confidence interval, completed hands, sessions, seats, exclusions and cost |

A 5,000-chip win ends the hand at 25,000 versus 15,000. Keep those endings in history. The next deal starts at 20,000 each, even after an all-in loss. The server assigns the button on each deal. A model session is a local memory boundary independent of the server token lifetime.

Hand N includes all N − 1 completed public hands in order, plus the current decision. Include the model’s own cards, blind posts, actions, visible board, settlements and opponent cards disclosed at showdown. Discard opponent cards on folds even when returned. Exclude computed tendencies, solver information, token and server totals. Hand 50 sees 49 earlier hands. Start a new session at hand 1 with empty history. Pause on context overflow and preserve the full input.

## Hosted API

Reviewed 2026-12-28 using the [maintainer’s API discussion](https://github.com/ericgjackson/slumbot2019/issues/49), [sample Python client](https://github.com/Gongsta/Poker-AI/blob/main/slumbot/slumbot_api.py) and [published terminal response](https://github.com/ericgjackson/slumbot2019/issues/26). These are the wire assumptions for offline tests. Verify them during [ALLIN-99](https://linear.app/gavin-zhao/issue/ALLIN-99).

Send one HTTPS JSON POST at a time to `https://slumbot.com`. Keep the latest valid nonempty token in private runner state. Replace it when the server rotates it and retain it when omitted. Require a token before acting. Reject HTTP failures, malformed JSON and API errors such as `error_msg` before advancing play.

| Endpoint | Request body | Expected response |
| --- | --- | --- |
| `/api/new_hand` | `{}` initially, then `{"token":"<current>"}` | New deal, possibly including the bot’s first action or an immediate fold |
| `/api/act` | `{"token":"<current>","incr":"b500"}` | Updated hand after one validated increment and any bot reply |

Read `client_pos` as 0 for BB and 1 for button/small blind. The button acts first preflop and the BB acts first after the flop. `hole_cards` holds the client’s two cards. `board` has 0, 3, 4 or 5 cards in deal order. Cards use rank and suit, e.g. `As` or `Td`.

Replay cumulative `action` from the blinds. Verify the previous action string against `old_action` when supplied, the submitted increment, seat, hole cards and board prefix. Treat unexplained changes as a synchronization error.

| Wire | All In |
| --- | --- |
| `f`, `k`, `c` | Fold, check, call, including an all-in call |
| `bN` | Bet or raise to the whole-chip **street total** N, inferred from existing wagers |
| `/` | Advance street. A called shove can omit remaining separators or include them all. |

For `b300` the BB has paid 100, the pot is 400 and the call costs 200. Raising to 500 adds 400 and sends `b500`. After `b300f`, return 200 to the button. The contested pot is 200 and the BB’s net is −100. After `b300c/`, a flop shove is `b19700`.

**Settlement.** A closed hand requires integer `winnings` from the client’s perspective, including zero for a split. Confirm the magnitude against matched contributions and the sign against the fold or revealed showdown winner. A called all-in requires the full board. Use only `winnings` for the hand’s net. Fields such as `won_pot`, `baseline_winnings` and `session_baseline_total` never enter the score. Check changes in `session_total` and `session_num_hands` where available, accounting for token or server session changes.

## Offline adapter

Install the project dependencies and run the [fixtures and tests](../tests/test_slumbot_adapter.py) from the repository root.

```sh
python -m pip install "jsonschema>=4.18,<5" "pokerkit==0.7.9"
python -m unittest tests.test_slumbot_adapter -v
```

The [adapter](../src/all_in/slumbot/adapter.py) uses PokerKit to replay betting and construct the existing [turn input](turn-input.md). Pass `reset_stack=STACK` to the shared decision client. Call it only for a turn with `legal_actions`. Validate the exact [action response](action-response.md) before sending.

```python
from src.all_in.slumbot import Session

session = Session()
deal = {"client_pos": 0, "hole_cards": ["As", "Ac"], "board": [], "action": "b300"}
turn = session.receive(1, deal)
assert turn["legal_actions"]["call_cost"] == 200
increment = session.encode({"action": "raise", "amount": 500})
assert increment == "b500"
hand = session.receive(1, {**deal, "old_action": "b300", "action": "b300b500f", "winnings": 300})
assert hand["result"]["player_net"] == 300
```

Reuse the hand number until settlement. A response with `result` completes the hand, even if the opponent folded before a decision. Repeated or out-of-order hand numbers fail. Create a fresh `Session` after 50 completions. Use `decode` to inspect a standalone saved snapshot. The [runner](../src/all_in/slumbot/runner.py) owns network requests and durable recovery.

## Run and score a match

The [completed Sol evaluation](../reports/openai_competitive_v1.md) contains one chronological [5,000-hand ledger](../runs/openai-competitive-v1/hands.jsonl). Use the [replay instructions](../reports/openai_competitive_v1.md#reproduction) to verify it offline.

Use the dependencies above. From the repository root, run the [match runner](../scripts/run_slumbot.py) on 51 synthetic hands to cross a session boundary. The scripted opponent folds or shoves for predictable payouts. These examples test accounting and require zero API credits.

```sh
python -m scripts.run_slumbot runs/slumbot-example
python -m scripts.score_slumbot runs/slumbot-example/hands.jsonl
```

Expect 26 wins of 20,000 chips and 25 wins of 50 chips, or 521,250 chips. The first hand of session two gets an empty history. The [scorer](../scripts/score_slumbot.py) writes `score.md` and `score.json` beside the input. Use `--output` to select another directory. To compare independent runs, supply the candidate first.

```sh
python -m scripts.score_slumbot runs/qwen/hands.jsonl --reference runs/sol/hands.jsonl --output runs/comparison
```

### Live execution and recovery

For [ALLIN-99](https://linear.app/gavin-zhao/issue/ALLIN-99), use a fresh run directory and the local `OPENAI_API_KEY`. Supply `--live --limit-usd AMOUNT` with the agreed total spending limit in dollars. The default pilot stops after one 50-hand session. Set `--pilot-sessions` before starting to use more. After the pilot checks, repeat the command with the same settings and append `--continue-after-pilot` to finish the 5,000-hand run. Eligible pilot hands already count. Use a separate run for an incompatible pilot and account for its spend when allocating the remaining budget.

The runner prints progress every ten hands. The manifest records metered API spending, reservations for uncertain charges, usage, latency, projected cost, estimated remaining seconds and the latest stop reason. A checkpoint is an absolute hand count. Repeating a command resumes the same run. Keep its directory name and settings fixed.

| File | Contents |
| --- | --- |
| `manifest.json` | Run plan, progress, timestamps and stop reason |
| `<run-id>.jsonl` | Decision journal with the exact input and its hash, attempts, replies, validation and cost |
| `messages.jsonl` | Sanitized Slumbot request increments and responses linked to decisions |
| `hands.jsonl` | One record per hand with the confirmed settlement or unresolved reason |
| `private.sqlite3` | Local recovery database containing the server token. Keep this file and its sidecars private. |

Each request is recorded before transmission. A confirmed response, settlement and latest token commit together. On restart the runner rebuilds the current session and reuses saved valid decisions. It rebuilds both public exports at each stop. A failed connection before transmission can be retried. An unconfirmed request blocks further play until the server outcome can be established. The public API has no documented reconciliation endpoint. An interrupted model request with unknown billing also pauses for review.

For a reviewed, unrecoverable Slumbot request, supply `--retire-unconfirmed REQUEST_ID` once. The runner checks the paused state and last request ID, flags the incomplete deal in the message journal, clears the server token and obtains a fresh deal. It preserves the history of settled hands, charges and original request IDs. The new deal gets distinct decision IDs. For a saved HTTP 403, use `--access-restored` only after verifying model access. The runner also checks model access before bounded retries of a new denial.

### Statistical checks

The [scorer](../src/all_in/slumbot/scoring.py) verifies each settlement against the public history and PokerKit. Exact duplicate rows count once, conflicting records stop scoring, and gaps in global hand numbering count as missing. The report lists completed hands, exclusions, unresolved hands and partial sessions. Seat rates use the number of included hands in that seat.

The interval uses 10,000 draws with seed 97098 and linearly interpolated 2.5th and 97.5th percentiles. Each draw selects whole sessions with replacement and divides total winnings by the sampled hand count. For a comparison, draw each model independently and subtract the reference rate from the candidate rate. The reporting rule requires at least ten contributing sessions per estimate. Fewer sessions, intervals spanning zero and zero bootstrap variation are flagged as inconclusive. An empty sample has undefined BB/100.

## Pilot, stopping and inclusion

1. Before paying for a decision, record protocol version, model settings, prompt hash, pilot size, spending limit, 5,000-hand target and stopping rules. Verify restart and scoring on saved examples.
2. Run complete pilot sessions covering both seats. Check the 50/100 posts, legal minimums, maximum shove and stack reset after wins and losses against the server. Verify fold returns, showdown payouts, board progression, token handling, disclosures and server totals as observed. Document any unobserved cases. Check that hand 50 has full history and the next session starts empty.
3. Measure decisions, tokens, latency and cost per hand over whole sessions. Check the projected cost and duration of 5,000 hands against the spending limit **before reviewing aggregate win rates**. Count eligible pilot hands once when the protocol, settings and checks match the final run. Exclude incompatible trials as a group and retain all costs.
4. Include every verified settlement, including splits and hands with zero model decisions. Count a single result per run/session/hand key. Stop at the locked count or before exceeding the agreed budget. Retain all completed hands in a partial final session, report the shortfall and state the reason.
5. Retry transient model failures on the identical input with bounded backoff. Reuse a recorded valid decision. On an illegal or malformed move record the error and pause without substituting a play. Pause on protocol drift, ambiguous settlement or an unrecoverable interruption. Reconcile uncertain server acceptance before resending any request. If unresolved, flag the hand, exclude it from scoring and pause the run. Resume from confirmed state. Record exclusions and interruptions regardless of outcome.

## Records and scoring

Use these fields for the runner’s sanitized export. Store only selected public fields. Keep credentials, authorization headers and live tokens out of exports, exceptions and model inputs.

| Record | Required fields |
| --- | --- |
| Run | Protocol version, run ID, model and settings, prompt hash, pilot and locked target, budget, start/end times, stop reason |
| Hand | Run ID, session ID, hand ID, within-session number, client seat, blinds, starting stacks, visible cards, board and cumulative actions |
| Decision | Decision ID, hand ID, input hash, model response ID and raw reply, validation status, submitted increment, usage, latency and cost |
| Settlement | Hand ID, status (pending, settled or unresolved), final pot, ending stacks, signed client net chips and BB, inclusion flag, exclusion reason if applicable |

Compute **BB/100 = 100 × sum of included net BB / included hands**, where each hand’s net BB equals signed chip winnings divided by its big blind. Compute the 95% interval by resampling whole sessions and recalculating the ratio, retaining the actual hand count of partial sessions. Compare models using independent samples. Include seat counts, pilot costs and any shortfall in the [competitive report](https://linear.app/gavin-zhao/issue/ALLIN-99).
