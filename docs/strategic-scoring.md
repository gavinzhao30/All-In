# Strategic scoring v1

Use the [offline scorer](../scripts/score_strategic.py) to compare a model's saved first replies with the [frozen benchmark](../reports/strategic_benchmark_v1.md). OpenAI and Qwen use the same rules. The scorer reads local files and requires neither an API key nor a running solver.

## Run it

From the project root, activate the [Python environment](../README.md#quick-start). By default the scorer reads the checked-in `manifest.json`, `inputs.jsonl` and `references.jsonl` in `runs/strategic-v1/`. Use `--benchmark PATH` for a copy elsewhere. It checks the input and reference hashes, solver settings, unique IDs and order against the [published manifest](../benchmarks/strategic/v1/manifest.json). A mismatch stops scoring. It does not rebuild trees.

```sh
python -m scripts.score_strategic runs/my-model.jsonl --name my-model
```

The default target is all 5,000 positions. For a planned subset, add `--count 100` to select the first 100 IDs in the frozen order. Choose the count before collecting responses. The scorer checks completeness against that selection and records whether the selection spans the full benchmark.

Use one file per model and run. Accepted inputs are a complete [DecisionClient journal](openai-client.md) or a compact JSONL file with one actual reply per ID. A compact record looks like this, with a placeholder for the real ID.

```json
{"id":"STR-example","raw_reply":"{\"action\":\"raise\",\"amount\":500}"}
```

For compact input, supply the original text, including malformed model outputs. Optionally include `input_sha256`, the SHA-256 of the canonical turn JSON. Omit unanswered IDs. Unknown or duplicate IDs cause an error. For a journal, use the frozen ID as `decision_id` and the same ID or null as `case_id`. Every start must carry the exact player input. The scorer pairs attempts in order, verifies hashes and grades the first actual reply even if a later attempt succeeds.

The [decision client](../src/all_in/clients/decision.py) retries transient request failures with the same input when `technical_retries` is set. A timeout, connection failure or blocked request earns no score. Resume collection with the original run settings and run the scorer again. Refusals, incomplete model responses, malformed JSON and illegal moves count as invalid first replies.

## Frozen rules

The [v1 configuration](../configs/strategic_scoring_v1.json) is pinned by its canonical SHA-256 in the scorer. A change requires a new scoring version. The current exclusion list is empty. Any future reference exclusion must include its ID and reason before scoring.

| Metric | Rule |
| --- | --- |
| Preferred action accuracy | Sum the solver frequencies of all sizes of each action type. Credit any legal type within 0.0001 of the highest total. |
| Solver-supported action rate | Credit every preferred type and any other legal type with combined frequency at least 5%. The cutoff is inclusive. |
| EV loss | Subtract the chosen action's EV from the best available action EV for the same hand and node. Lower is better. |

The 5% threshold is a benchmark convention that gives credit to meaningful alternatives and limits the influence of tiny frequency estimates. The tie tolerance is 0.01 percentage point. For reporting groups only, the first maximum in solver order assigns each position to one reference action. All-in calls, bets and raises retain their respective action types.

For example, suppose the solver folds 5%, calls 40% and raises at two sizes with frequencies of 30% and 25%. The combined raise frequency is 55%. Any legal raise earns both action credits. Calling and folding earn support credit only. The EV calculation uses the actual chosen size.

### EV for custom sizes

Use the [action contract](action-response.md). A bet or raise amount is the player's total commitment on the street. The [EV helper](../src/all_in/solvers/ev.py) uses three methods.

| Method | Treatment |
| --- | --- |
| `direct` | Use the saved value for the action and exact size. |
| `linear` | Interpolate in chips between the two adjacent sizes of the same action. Save both endpoints. |
| `unavailable` | The frozen tree lacks a value and a valid bracket. Keep the action scores and omit this EV from loss statistics. |

A fresh solve with an extra branch can change the equilibrium. The scorer uses only the frozen tree for each decision. Development solves with additional sizes measure approximation error separately.

If a 30-chip raise has EV −1 and a 50-chip raise has EV −4, a raise to 40 has estimated EV −2.5. With best EV −1, a 10-chip big blind and a 15-chip pot, the loss is 1.5 chips, **0.15 BB** or **10% of the pot**. The pot is the amount visible immediately before the decision.

## Read the output

The scorer writes two private files under `runs/strategic-scores/<name>/`. Use a different name for each model or selection. Rerunning with the same name refreshes both files.

- `scores.jsonl` contains one row per selected ID in frozen order. Outcomes are preferred, supported alternative, unsupported legal choice, invalid, pending or excluded. Legal rows include the action, all-in flag, reference frequency, EV method, bracket and losses.
- `summary.json` contains overall results and breakdowns by stack depth, street and reference action. It also records hashes of the scoring rules, public benchmark manifest, selected IDs, input records and scored rows. JSON hashes use compact, key-sorted serialization.

Both action rates use two denominators. **Evaluated** includes invalid replies as misses. **Legal** includes only legal first replies. The supported hit count includes preferred choices. Rates are fractions from 0 to 1. EV coverage reports available and unavailable counts and the available fraction of each denominator.

Each EV group reports its count, mean, median and nearest-rank 95th percentile in BB and percentage of pot, calculated per decision. Combined statistics pool all direct and interpolated losses with equal weight per position. Missing statistics are null. Pending or excluded IDs appear separately, keep the run incomplete and cause the command to exit with code 2 after writing the results.

See the [validation report](../reports/strategic_scoring_validation_v1.md) for synthetic controls, error measurements and interpretation limits.
