# All In

All In is a project to train a language model to play **heads-up no-limit Texas Hold’em**. In this two-player cash game, the model will choose every action and bet size, adapt to the opponent’s play during a match, and explain individual decisions on request.

The main research question is whether training a model on poker decisions and then letting it play simulated matches improves its results against unfamiliar opponents. A second question is how much the model gains from remembering earlier hands.

**Available today.** You can [inspect a turn input](docs/turn-input.md), [follow a match across three hands](docs/match-history.md#follow-a-match), [check a model response](docs/action-response.md#check-a-response-locally) and [run all 100 technical positions offline](#try-the-decision-client-offline). The [GPT-6.2 Sol strategic evaluation](reports/openai_strategic_v1.md) covers **5,000 decisions** against OpenSolver. In the [GPT-6.2 Sol technical evaluation](reports/openai_technical_v1.md), **100/100** first replies passed every applicable check. The full simulator, trained player and play-money app are planned. The [Linear project](https://linear.app/gavin-zhao/project/all-in-0788263481e4) tracks progress.

[Quick start](#quick-start) · [Decision client](docs/openai-client.md) · [Gameplay](#how-a-match-will-work) · [Technical suite v1](docs/postflop-benchmark.md) · [Curriculum](#what-the-model-will-learn) · [Training data](#training-data-and-pilot) · [Training stages](#how-the-model-will-learn) · [Evaluation](#how-we-will-measure-progress) · [Repository layout](#repository-layout) · [Roadmap](#roadmap)

## Quick start

You’ll need **Git** and **Python 3.14** with the `venv` module. The setup below uses only the Python standard library. The [response checker](docs/action-response.md#check-a-response-locally) uses `jsonschema`. Install [PokerKit for full technical verification](docs/postflop-benchmark.md#verify-and-reproduce). These checks need neither a GPU nor an API key.

### 1. Clone the repository

Run these commands from the directory where you want to keep the project. If you already have a checkout, open its root directory and go to step 2.

```sh
git clone https://github.com/gavinzhao30/All-In.git
cd All-In
```

### 2. Create and check a local Python environment

Choose the commands for your operating system. They run Python directly from the virtual environment, so activation is optional.

**Windows (PowerShell)**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -c "import sys; assert sys.prefix != sys.base_prefix; print('All In environment ready:', sys.version.split()[0])"
.\.venv\Scripts\python.exe -m pip check
```

**macOS or Linux**

```sh
python3.14 -m venv .venv
.venv/bin/python -c "import sys; assert sys.prefix != sys.base_prefix; print('All In environment ready:', sys.version.split()[0])"
.venv/bin/python -m pip check
```

### 3. Check the output

The first check confirms that Python is running inside the virtual environment. The second checks for missing or incompatible package dependencies. You should see output like this, with your own Python patch version.

```text
All In environment ready: 3.14.7
No broken requirements found.
```

If cloning fails, check that the GitHub account you use with Git can open [the repository](https://github.com/gavinzhao30/All-In). If Python reports a different version, use the path to your Python 3.14 executable when creating `.venv`.

### Try the decision client offline

From the repository root, use the virtual environment created above. On Windows, run the following commands.

```powershell
.\.venv\Scripts\python.exe -m pip install "jsonschema>=4.18,<5"
.\.venv\Scripts\python.exe -m scripts.run_offline_decisions
```

On macOS or Linux, use `.venv/bin/python` in both commands. The [offline runner](scripts/run_offline_decisions.py) loads all 100 verified inputs, sends them to a local stand-in and checks the replies. **No API key or paid requests are involved.** The stand-in checks when possible and otherwise calls. A successful run verifies the software path. It gives no information about the strength of a real model.

The first run writes `runs/offline-sol-v1.jsonl`. Repeat the command to reuse all 100 records with zero new requests. See the [client guide](docs/openai-client.md) for a custom raise example, spending limits and recovery after interruptions.

## How a match will work

The player sets both starting stacks and the blinds, the two mandatory bets that start each hand. The blinds stay fixed throughout the match.

Each player receives two private cards. They can bet before any shared cards appear, then again as the dealer reveals three cards (the flop), a fourth (the turn), and a fifth (the river). A fold gives the pot to the other player. If both players reach showdown, the best five-card hand wins, with ties splitting the pot.

After each hand, both players keep their balances and the dealer button moves to the other seat. The match ends when a player runs out of chips or the configured hand limit is reached.

Three components will handle each turn.

1. **PokerKit** is the rules engine. It deals cards, tracks the pot and stacks, determines legal actions and bet sizes, and awards the pot.
2. **The match runner** builds a JSON snapshot of the acting player’s view. It includes that player’s two cards, the public board, betting history, both seats’ starting and remaining stacks, current commitments, the cost to call and the minimum and maximum legal bet or raise.
3. **The language model** chooses one legal action and the exact amount when needed. It can fold, check, call, bet, or raise as the situation permits. It can choose any legal size, including an all-in.

The runner submits the choice to PokerKit. If the reply is malformed or illegal, the runner preserves the game state and gives the model a limited number of retries. If those fail, it stops the run and saves the last valid state for review.

### Example turn

Suppose both players start with 1,000 chips. The model posts the small blind of 5 and the opponent posts the big blind of 10. The pot is 15. The model acts first and chooses to raise to **37 chips**.

For a bet or raise, `amount` is the player’s total contribution for this betting round after the action. Here `amount` is 37. The model has already posted 5, so it adds 32 more.

| Quantity | Calculation | Result |
| --- | --- | ---: |
| Model’s remaining stack | 1,000 − 5 − 32 | 963 |
| Pot after the raise | 15 + 32 | 47 |
| Opponent’s cost to call | 37 − 10 | 27 |

The [action response](docs/action-response.md) is `{"action":"raise","amount":37}`. A fold, check or call omits `amount`. An all-in uses the appropriate call, bet or raise.

For example, if the opponent bets 80 and the model has only 50 left with nothing committed on this street, `call_cost` is 50 and `call_is_all_in` is true. The model can call with `{"action":"call"}` or fold.

For a separate example, open the [flop decision in JSON](examples/turn-input/flop-facing-bet.json). The player can [fold](examples/action-response/valid/fold.json), [call](examples/action-response/valid/call.json) or raise to any total from 60 through 970. The [input guide](docs/turn-input.md#reconstruct-the-hand) explains those limits. The [response guide](docs/action-response.md#why-a-response-can-fail) shows why a check or a raise to 59 fails.

### Memory and explanations

Every turn includes **the entire player-visible match so far**. On [hand 1](examples/turn-input/match-start.json), `match_history` is empty. On [hand 3](examples/turn-input/match-hand-3.json), it contains the full actions and results of both earlier hands. The model sees the opponent's cards from the showdown in hand 1. The cards folded in hand 2 stay hidden. A new match clears the history.

The model receives raw hands without opponent statistics, style labels or summaries. The [history checker](docs/match-history.md#validate-a-snapshot) rejects missing or out-of-order hands and keeps private replay data separate. The future runner must flag a context limit before sending an incomplete match.

During play, the model returns just its decision. After a hand, the player can select **Explain this play** to review an action. The explanation uses the saved information available at that turn. For example, an explanation of a flop bet can discuss an opponent’s earlier raises, but it cannot use the river card or the eventual winner.

## What the model will learn

The curriculum covers eight skills. The same hand can teach several of them. For example, a river call depends on the price, the hands the opponent could hold, and the evidence that this opponent bluffs.

### 1. Rules and chip accounting

Start with hand rankings, the best five cards, kickers, ties, split pots and uncalled bets. Then switch seats and trace the button, blinds and action order from preflop to showdown. Include opening bets, minimum raises, reraises, exact and short all-in calls, and short all-in raises.

The minimum full opening bet on the flop, turn or river is one big blind. A full raise increases the current wager by at least the last full bet or raise increment on that street. For example, a bet of 30 followed by a raise to 80 sets the next minimum total at 130. PokerKit will supply the actual legal bounds, including any short all-in exception. Separate exercises ask the model to calculate those bounds from a betting sequence.

Two quantities put the chip counts in context.

- **Effective stack** is the smaller of the two stacks at the start of a hand. It limits how much one player can win from the other.
- **Stack-to-pot ratio (SPR)** at the start of a street is the smaller remaining stack divided by the pot. A 300-chip effective stack behind a pot of 100 gives an SPR of 3.

### 2. Poker mathematics

Teach equity as the expected share of the pot against a range of possible hands. Count possible hands after removing known cards and weight them by how often the opponent would play them. Enumerate future boards and distinguish outs (cards that improve a hand) from cards that actually win the pot. Include ties, overlapping draws and hands that can improve again after falling behind.

**Worked example.** On the river, the pot contains 150 chips including the opponent’s bet. It costs 50 to call. Assume no rake or ties.

| Question | Calculation | Result |
| --- | --- | ---: |
| How often must a call win to break even? | 50 / (150 + 50) | 25% |
| What is the expected value (EV) of calling at a 30% win rate? | 0.30 × 150 − 0.70 × 50 | +10 chips |
| What if the win rate drops to 20%? | 0.20 × 150 − 0.80 × 50 | −10 chips |

Folding has zero EV from this point forward. On earlier streets, compare the same immediate pot odds under different future payouts. **Implied odds** account for extra chips a player can win later. **Reverse implied odds** account for extra chips they can lose, even after improving.

For a bluff risking 50 to win 100 with zero equity if called, the break-even fold rate is 50 / (100 + 50), or one third. Compare that risk and reward with a semi-bluff that can still win at showdown.

### 3. Game theory

Use small games with known payoffs to study decisions under incomplete information. A **pure strategy** always takes the same action in a given situation. A **mixed strategy** randomizes among choices with specified probabilities. In a **Nash equilibrium**, neither player can gain by changing only their own strategy.

- Solve a river bluffing game. Find the frequencies that make the opponent indifferent between calling and folding. Connect the value-to-bluff ratio to range balance and game theory optimal (GTO) play.
- Derive the minimum defense frequency under the assumptions of a simple zero-equity bluff. Change the assumptions and check when the shortcut fails.
- Calculate a best response to a player who bluffs too often. Quantify exploitability by checking how much an opponent could gain by responding optimally in the solved game.
- Work through counterfactual regret minimization (CFR) in a small game. Group hidden states the player cannot distinguish, compare the expected value of each alternative, accumulate regret and use positive regrets to update action probabilities.

### 4. Strategy and bet sizing

A range describes the hands a player could hold and how likely each is. Training examples will vary one factor at a time so a changed decision can be traced to a different price, range, board or stack.

| Situation | Decisions to practice |
| --- | --- |
| Preflop | Button opening ranges, limps, blind defense, three-bets, four-bets and shoves. Compare suited and offsuit hands at short and deep stacks. |
| Flop | Read dry, connected, paired and suited boards. Identify who has stronger hands on average (range advantage) and who holds more of the strongest hands (nut advantage). |
| Flop and turn | Compare continuation bets, check-raises, slow plays, semi-bluffs and checking for pot control. Study how position and pressure affect the share of equity a player can realize. |
| Turn and river | Decide when to bet a second or third time, give up, bluff catch, or bet for thin value against slightly weaker hands. Identify blockers and unblockers by counting which calling hands and missed draws are still possible given our cards. |
| Sizing | Compare polarized ranges of strong hands and bluffs with merged ranges that also bet medium-strength hands. Try small, half-pot, large and pot-sized bets, overbets, all-ins and unconventional legal amounts. |

For **geometric sizing**, plan bets across several streets at a similar fraction of the growing pot to reach an all-in by the river if called. Round to whole chips and recalculate after every action. Live play allows any legal whole-chip size. A solver reference may cover only a subset of those sizes.

### 5. Opponent modeling

The model will practice deriving these measures from raw hands. Only count situations where the opponent could take the action. Keep the observation counts and reference rates in the exercise answers and evaluation data, outside the player's decision input.

| Evidence | What to infer |
| --- | --- |
| Voluntarily put money in the pot (VPIP), preflop raise rate (PFR) and three-bet frequency | How widely the opponent enters pots and how often they apply pressure preflop |
| Aggression frequency, check-raise rate and folds to continuation bets | Where the opponent attacks or gives up |
| Showdown frequency, revealed bluffs and sizing by street | What the opponent takes to showdown and whether bet sizes carry useful information |

Two bluffs in three observed showdowns provide limited evidence. Larger samples can still be biased because folded cards usually stay hidden. A requested review should acknowledge uncertainty when evidence is weak. Keep private opponent profiles and scoring labels out of the model’s input.

### 6. Exploitative play

Return to the 50-chip river call above. Suppose the model beats all bluffs and loses to every value bet. An estimated 30% bluff rate makes the call worth +10 chips. At 20%, folding is better. Give the model identical cards and prices with two different visible histories and check whether the evidence is strong enough to change the decision.

Practice wider opens and selective bluffs against excessive folds, and thinner value bets and fewer bluffs against frequent callers. Include opponents who use predictable sizes or rarely check-raise.

Include a counterexample for each adjustment where it costs chips. The goal is to learn when to deviate and when to return to a more balanced mix. Training will determine the model’s opening strategy and how quickly it adapts.

### 7. Long-term adaptation

Test how the model weighs recent hands against older evidence, distinguishes a strategy change from a random streak, and reacts when an opponent starts exploiting its adjustments. During a match the model uses visible history with its weights fixed. Training updates take place between experiments.

### 8. Decision interpretation

Pair an action-only turn with a separate request to review that play. Use the saved decision and facts available at that turn to teach the model to check its arithmetic, compare plausible alternatives, state uncertainty about the opponent’s range and acknowledge mistakes.

## Training data and pilot

Begin with **500–1,000 verified training examples**. This pilot trains Qwen. The [OpenAI pilot](#openai-technical-baseline) measures response validity, latency and cost. The 20,000-example mix below is a proposed expansion target. Revisit the allocation after measuring pilot quality, token usage, GPU memory and run time. Count each example once by primary skill and use secondary tags for overlap. [ALLIN-65](https://linear.app/gavin-zhao/issue/ALLIN-65/set-the-pilot-sample-mix-and-scaling-targets) tracks the allocation and [ALLIN-66](https://linear.app/gavin-zhao/issue/ALLIN-66/publish-a-checked-pilot-dataset-and-split-manifest) covers the dataset audit.

| Primary category | Share | Pilot examples | Expansion target | Linear lessons |
| --- | ---: | ---: | ---: | --- |
| Fundamentals and legal actions | 5% | 25–50 | 1,000 | [ALLIN-44](https://linear.app/gavin-zhao/issue/ALLIN-44/label-hand-rankings-and-showdown-outcomes), [ALLIN-45](https://linear.app/gavin-zhao/issue/ALLIN-45/build-legal-action-drills-for-both-seats), [ALLIN-46](https://linear.app/gavin-zhao/issue/ALLIN-46/vary-effective-stacks-and-stack-to-pot-ratios) |
| Poker mathematics | 15% | 75–150 | 3,000 | [ALLIN-24](https://linear.app/gavin-zhao/issue/ALLIN-24/teach-pot-odds-ev-and-bluff-break-even-points), [ALLIN-47](https://linear.app/gavin-zhao/issue/ALLIN-47/work-out-equity-outs-and-removal-effects), [ALLIN-48](https://linear.app/gavin-zhao/issue/ALLIN-48/compare-immediate-odds-with-future-gains-and-losses) |
| Game theory | 10% | 50–100 | 2,000 | [ALLIN-50](https://linear.app/gavin-zhao/issue/ALLIN-50/solve-a-small-bluff-and-bluff-catch-game), [ALLIN-51](https://linear.app/gavin-zhao/issue/ALLIN-51/compute-a-best-response-and-its-exploitation-risk), [ALLIN-52](https://linear.app/gavin-zhao/issue/ALLIN-52/trace-one-round-of-counterfactual-regret-minimization) |
| Preflop decisions | 10% | 50–100 | 2,000 | [ALLIN-54](https://linear.app/gavin-zhao/issue/ALLIN-54/build-a-heads-up-preflop-range-exercise) |
| Postflop decisions | 20% | 100–200 | 4,000 | [ALLIN-55](https://linear.app/gavin-zhao/issue/ALLIN-55/map-flop-textures-to-range-and-nut-advantage), [ALLIN-56](https://linear.app/gavin-zhao/issue/ALLIN-56/build-flop-and-turn-decision-pairs), [ALLIN-57](https://linear.app/gavin-zhao/issue/ALLIN-57/label-river-value-bets-bluffs-and-bluff-catches) |
| Bet sizing | 10% | 50–100 | 2,000 | [ALLIN-58](https://linear.app/gavin-zhao/issue/ALLIN-58/exercise-the-full-range-of-legal-bet-sizes), [ALLIN-59](https://linear.app/gavin-zhao/issue/ALLIN-59/plan-geometric-sizing-across-streets) |
| Opponent modeling | 10% | 50–100 | 2,000 | [ALLIN-61](https://linear.app/gavin-zhao/issue/ALLIN-61/count-opponent-tendencies-from-visible-hands), [ALLIN-62](https://linear.app/gavin-zhao/issue/ALLIN-62/teach-uncertainty-in-playstyle-estimates) |
| Exploitative play | 10% | 50–100 | 2,000 | [ALLIN-63](https://linear.app/gavin-zhao/issue/ALLIN-63/pair-observable-leaks-with-profitable-responses) |
| Long-term adaptation | 5% | 25–50 | 1,000 | [ALLIN-64](https://linear.app/gavin-zhao/issue/ALLIN-64/teach-recency-and-counter-adaptation) |
| Requested explanations | 5% | 25–50 | 1,000 | [ALLIN-25](https://linear.app/gavin-zhao/issue/ALLIN-25/add-examples-for-explanations-on-request) |
| **Total** | **100%** | **500–1,000** | **20,000** | |

Use verified worked hands, expert decisions and solver outputs with permission for the intended use. Record source versions, solution assumptions, quality checks and sampling seeds. Replay legal actions and payouts through the engine and independently check numerical answers. Save target actions and reference distributions separately from the player view.

Keep whole matches, variants of the same hand and near-duplicates together when splitting the data. Use training examples for weight updates, development cases for diagnosing errors, and unseen release cases for the final comparison. Reserve the benchmark positions and evaluation opponents from training. Track inclusion and exclusion by stable IDs in a versioned manifest.

## How the model will learn

We’ll start with **Qwen3.5-4B**. The training process will distinguish three kinds of examples so the model can practice calculations without narrating every turn.

| Task | What the model sees | What it should return |
| --- | --- | --- |
| Concept exercise | A poker question with enough information to solve it | A checked calculation or explanation, such as the break-even equity for a call |
| Live decision | A snapshot of the acting player’s view | One legal action with an exact amount if betting or raising |
| Requested review | The saved snapshot, the action taken and a request to explain | An assessment of that specific play, including alternatives and uncertainty |

### Supervised training

1. **Measure the starting point.** Run the original model through the same questions, saved decisions and matches we’ll use for comparison. Save the model revision, prompt, generation settings and results.
2. **Run the supervised pilot.** Low-rank adaptation (LoRA) keeps the original weights fixed and trains a small set of additional weights called an adapter. Train on the answer portion of each example. Save the adapter, reload it in a fresh process and run a hand. Compare results to the original model before expanding the data. If the pilot struggles, diagnose the examples and training setup before considering a larger model such as Qwen3.5-9B.
3. **Teach strategy by imitation.** Sample verified expert or solver decisions in their intended proportions. For example, an illustrative strategy might check 40%, bet one third of the pot 35% and bet three quarters of the pot 25%. Sampling only the most common choice would turn this into 100% checks. In live play the model still chooses just one action.
4. **Teach opponent-specific adjustments.** Hold the current decision fixed and change only the visible history. Include strong evidence, conflicting evidence and cases where no change is justified. Compare against a model trained for a similar number of steps without the history lessons.

Save a checkpoint at each stage. Compare them under identical conditions and carry the strongest supported version into match experiments. A later checkpoint can forget earlier skills.

### Learning through play

5. **Test memory with fixed weights.** Play paired matches with and without earlier hands. This isolates what the model can learn about its opponent during play. The history-free condition is an evaluation control only. The playable version always receives the full match.
6. **Train from simulated returns.** In reinforcement learning, chips won or lost, expressed in big blinds, provide feedback on decisions. Start with scripted opponents and add self-play against frozen copies of earlier models. Rotate seats, opponents and stack depths. Check reward calculations on wins, losses, ties and returned bets before updating any weights.
7. **Improve one weakness at a time.** Replay a recurring development error, rule out an engine or data bug, and create verified examples and counterexamples. Train a candidate and compare it with the current model. Advance it to a separate release test only if the results justify it. Keep the previous version ready for rollback.

## How we will measure progress

Before training, [record the comparison protocol](https://linear.app/gavin-zhao/issue/ALLIN-71/freeze-the-comparison-protocol-before-training). Agree on sample sizes, model settings, acceptable regressions and how to report uncertainty. Keep the final release cases sealed while improving the model. An inconclusive result is a valid outcome.

| Question | Test | Evidence |
| --- | --- | --- |
| Does the model understand poker? | New problems with independently checked answers | Accuracy and error counts by topic |
| Does it return usable actions? | Technical suite and simulated hands | Legality of the first model reply, sizing within legal limits, failed turns and time per decision |
| Does it make sound decisions? | Score the first reply to each held-out OpenSolver position | Preferred action accuracy, solver-supported action rate and EV loss by street and stack depth |
| Can it compete? | Play hosted Slumbot sessions with full visible history | Net big blinds per 100 hands and a 95% confidence interval |
| Can it adapt profitably? | Paired matches against unfamiliar opponents, with memory on and off | Change in returns, response speed and false adjustments |

OpenAI and Qwen share the technical, strategic and competitive benchmarks. Qwen also takes the knowledge quiz and plays the adaptation experiments. A solver can support several actions in one position. We use its frequencies to score the model’s single choice.

### OpenAI baseline

[Milestone 3](https://linear.app/gavin-zhao/project/all-in-0788263481e4/overview#milestone-ec4d6936-2354-4843-b1bd-b5484501b780) uses the same [decision client](docs/openai-client.md) for three separate results. The [current baseline](configs/openai_baseline.json) is **GPT-6.2 Sol** (`gpt-6.2-sol`) with **medium reasoning** for technical correctness, strategic decisions and competitive matches. Qwen uses the same technical and strategic cases. Slumbot deals independent hands to each model under the same match rules.

| Evaluation | Inputs | Report |
| --- | --- | --- |
| [Technical correctness](https://linear.app/gavin-zhao/issue/ALLIN-8) | Frozen technical suite | Share of positions with a valid, legal first model reply |
| [Strategic decision quality](https://linear.app/gavin-zhao/issue/ALLIN-89) | Separate heads-up positions with offline OpenSolver references | Preferred action accuracy and solver-supported action rate group legal sizes by type. EV loss accounts for sizing in BB and as a share of the pot. |
| [Competitive performance](https://linear.app/gavin-zhao/issue/ALLIN-94) | [Slumbot](docs/slumbot-protocol.md), 50 hands per session, fresh 200 BB stacks per hand | Net BB/100 with a 95% confidence interval across sessions |

#### OpenSolver validation

[ALLIN-90](https://linear.app/gavin-zhao/issue/ALLIN-90) validates a single offline reference strategy for each development position. The [setup guide](docs/solver-integration.md) explains how to reproduce the runs. The [feasibility report](reports/opensolver_feasibility_v2.md) covers convergence, memory, independent payoff checks and interpolation errors.

The [configuration](configs/opensolver.json) uses 100 weighted flops for preflop play. Betting continues for at most one more street after the decision street. A flop decision accounts for turn bets and a checked river. A decision starting on the turn includes river betting. Current-street sizes are expanded. Future bets are half pot, pot or all-in, with all-in raises. The LLM can choose any legal whole-chip size. Its inputs exclude solver data and private ranges.

[ALLIN-91](https://linear.app/gavin-zhao/issue/ALLIN-91) froze **5,000 held-out decisions**, with 1,000 at each starting effective stack of 12.5, 25, 50, 100 and 200 BB. The [benchmark report](reports/strategic_benchmark_v1.md) covers the sample, solver actions and independent river EV checks.

[ALLIN-92](https://linear.app/gavin-zhao/issue/ALLIN-92) added an [offline scorer](docs/strategic-scoring.md) for saved OpenAI and Qwen replies. It measures preferred action accuracy, solver support at a 5% threshold and size-sensitive EV loss. The [validation report](reports/strategic_scoring_validation_v1.md) covers three synthetic strategies, interpolation errors and the effect of rare, high-loss decisions on the mean.

The [strategic benchmark guide](benchmarks/strategic/v1/README.md) documents local generation, checkpoint reuse and verification. The repository includes the frozen turns, solver references and Sol responses for offline replay. Reserve these files for evaluation and exclude them from training and tuning.

#### OpenAI strategic baseline

[ALLIN-93](https://linear.app/gavin-zhao/issue/ALLIN-93) evaluated **GPT-6.2 Sol with medium reasoning**. All 5,000 first replies were legal. The 100-position checkpoint counts once in the total metered cost of **$8.412450**.

| Measure | Result |
| --- | --- |
| Preferred action accuracy | 3,804 / 5,000 · **76.08%** |
| Solver-supported action rate | 4,323 / 5,000 · **86.46%** |
| Mean EV loss | **1.369 BB** per covered decision · **2.293%** of pot |
| EV coverage | 4,890 / 5,000 · **97.80%** including 462 interpolations |

The median loss was zero. The largest 131 losses accounted for 79.46% of measured BB loss. These isolated decisions cannot establish win rate. See the [report](reports/openai_strategic_v1.md), [aggregate JSON](reports/openai_strategic_v1.json), [run settings](configs/openai_strategic_v1.json) and [offline replay instructions](reports/openai_strategic_v1.md#reproduce-the-results).

#### OpenAI technical baseline

The [technical evaluation suite](benchmarks/v1/benchmark-manifest.json) contains **100 frozen inputs**, 25 each for [preflop](docs/preflop-benchmark.md#position-index), [flop](docs/postflop-benchmark.md#flop), [turn](docs/postflop-benchmark.md#turn) and [river](docs/postflop-benchmark.md#river). [ALLIN-9](https://linear.app/gavin-zhao/issue/ALLIN-9/build-25-preflop-technical-evaluation-positions) and [ALLIN-10](https://linear.app/gavin-zhao/issue/ALLIN-10/build-75-postflop-technical-evaluation-positions) cover the inputs. [Verify or reproduce them locally](docs/postflop-benchmark.md#verify-and-reproduce) without model calls.

**Every legal response in the required format passes.** The suite measures whether the app can use a model's reply. It cannot measure poker strength. For example, [PF-025](benchmarks/v1/preflop/PF-025.json) accepts either a fold or a call. A check fails because the player faces a wager. The eight input pairs test changes to cards, betting amounts or complete raw histories. No pair requires the model to change its decision.

Send only the turn JSON to the model. Keep all cases, histories and close variants out of training. Apply the [same technical checks](docs/postflop-benchmark.md#using-a-position) to OpenAI and each Qwen version. Count one result per position. Retry connection failures with the same input and exclude them from results. Score the first model reply even if a later retry fixes a formatting or legality error. Report errors by street, latency, tokens and cost.

**GPT-6.2 Sol with medium reasoning** passed **100/100** positions on the first model reply. The [combined report](reports/openai_technical_v1.md) includes the ten pilot decisions from [ALLIN-11](https://linear.app/gavin-zhao/issue/ALLIN-11) and 90 new decisions from [ALLIN-12](https://linear.app/gavin-zhao/issue/ALLIN-12). Together they used **$0.180598** in metered tokens. All 24 bets and 16 raises used legal amounts. Median response time was **1.582 seconds** and the mean was **1.782 seconds**.

Use the [JSON results](reports/openai_technical_v1.json) to compare model versions or [replay the saved decisions offline](reports/openai_technical_v1.md#reproduction).

### Competitive evaluation against Slumbot

GPT-6.2 Sol finished **5,000 hands against Slumbot at −13.51 BB/100**. The 95% confidence interval spans −44.42 to +16.03 BB/100. Sol lost 675.73 BB in the sample, and the interval includes both winning and losing long-run rates. See the [competitive report](reports/openai_competitive_v1.md), [JSON results](reports/openai_competitive_v1.json) and [combined dataset](runs/openai-competitive-v1/).

The [protocol](docs/slumbot-protocol.md) uses 100 sessions of 50 hands. Each deal starts with 20,000 chips per player at 50/100 blinds. Hand 50 includes all 49 earlier visible hands. The next session starts with empty history. Sol gained 1,309.50 BB at showdown and lost 1,985.23 BB in hands that ended with a fold. [Hand and betting breakdowns](reports/openai_competitive_v1.md#where-the-chips-went) · [Offline replay](reports/openai_competitive_v1.md#reproduction)

Account credits fell by **$208.58** during the evaluation period. The runner’s **$169.52** estimate included earlier excluded play and omitted the premium for cache writes. Estimated write costs explain most of the difference. Exact attribution requires itemized billing data. [Cost reconciliation](reports/openai_competitive_v1.md#api-costs)

### Qwen adaptation experiments

Replay paired deals with seats swapped across several stack depths. Use unseen versions of tight and loose, aggressive and passive opponents, including frequent callers, extreme aggressors, very selective players, balanced players and opponents that adapt.

One test uses a conservative opponent for hands 1–50, aggressive play for hands 51–100, then conservative play again for hands 101–150. Keep the schedule hidden. Include stable opponents and changes at unpredictable times. Track how many relevant opportunities precede a sustained adjustment, how often the model reacts to noise and whether it recovers when an opponent counters its strategy.

The main match metric is **big blinds won per 100 hands (bb/100)**. Winning 30 chips over 100 hands with a big blind of 10 gives +3 bb/100. Report results by opponent and stack depth, with confidence intervals based on whole matched sessions because hands share history. A positive match result alone cannot establish that a strategy is at equilibrium.

## Repository layout

The [turn input schema](schemas/turn-input.schema.json) defines what the player sees. The [match history guide](docs/match-history.md) explains how earlier hands are included. The [action response schema](schemas/action-response.schema.json) defines what the player can send back. The [checker](scripts/validate_action.py) applies both to [paired examples](docs/action-response.md#valid-decisions).

The [model client](src/all_in/clients/decision.py) uses the [versioned prompt](prompts/poker_decision_v1.txt) and [baseline settings](configs/openai_baseline.json). The repository reserves the following locations for code and local artifacts.

| Path | Purpose |
| --- | --- |
| `src/all_in/` | Decision client and the [offline solver integration](src/all_in/solvers/) |
| `data/raw/` | Original hand histories and source datasets |
| `data/processed/` | Prepared examples, with training and evaluation sets kept separate |
| `reports/` | Reviewed evaluation results, including the [OpenAI technical evaluation](reports/openai_technical_v1.md) |
| `runs/` | Frozen strategic benchmark and both completed Sol evaluations. Other local journals and solver outputs are ignored. |
| `checkpoints/` | Saved model weights and LoRA adapters |

Git tracks the frozen strategic benchmark and both completed Sol runs. Local datasets, other run output and model checkpoints are ignored. Set `OPENAI_API_KEY` in the environment only for live use. The client does not load `.env` automatically. Keep real credentials out of shared files.

### Recording a run

To tie an experiment to the code that produced it, run these commands before starting.

```sh
git status --short
git rev-parse HEAD
```

A clean checkout prints nothing for the first command. Record the second command’s commit ID with the dataset version, base model revision, adapter, prompt, generation settings, opponent versions and deal seeds. If the first command lists changes, the commit ID alone won’t capture those edits.

## Roadmap

The [All In project](https://linear.app/gavin-zhao/project/all-in-0788263481e4) tracks the work. Each link below opens a parent issue with the implementation tasks underneath it. The curriculum is in milestone 5. Set up the independent tests in milestone 6 before updating the model.

| Milestone | Deliverable | Linear parent issues |
| --- | --- | --- |
| 1. Project setup | A shared repository and reproducible Python setup | [ALLIN-1](https://linear.app/gavin-zhao/issue/ALLIN-1/set-up-the-project-repo) |
| 2. Model interface | One format for turn inputs, actions, sizing and history | [ALLIN-4](https://linear.app/gavin-zhao/issue/ALLIN-4/define-one-format-for-poker-decisions) |
| 3. OpenAI baseline | Technical correctness, strategic action agreement, EV loss and Slumbot BB/100 | [ALLIN-8](https://linear.app/gavin-zhao/issue/ALLIN-8), [ALLIN-86](https://linear.app/gavin-zhao/issue/ALLIN-86), [ALLIN-89](https://linear.app/gavin-zhao/issue/ALLIN-89), [ALLIN-94](https://linear.app/gavin-zhao/issue/ALLIN-94) |
| 4. PokerKit simulator | A complete hand, replayable matches and a model-controlled seat | [ALLIN-13](https://linear.app/gavin-zhao/issue/ALLIN-13/run-a-single-heads-up-cash-game-hand), [ALLIN-16](https://linear.app/gavin-zhao/issue/ALLIN-16/run-and-replay-a-full-match), [ALLIN-19](https://linear.app/gavin-zhao/issue/ALLIN-19/connect-an-llm-player) |
| 5. Curriculum and training data | Rules and math, game theory, strategy, opponent lessons and an audited dataset | [ALLIN-43](https://linear.app/gavin-zhao/issue/ALLIN-43/teach-the-rules-and-mathematics-behind-a-decision), [ALLIN-49](https://linear.app/gavin-zhao/issue/ALLIN-49/teach-equilibrium-and-strategic-reasoning), [ALLIN-53](https://linear.app/gavin-zhao/issue/ALLIN-53/teach-strategy-across-streets-and-stack-depths), [ALLIN-60](https://linear.app/gavin-zhao/issue/ALLIN-60/teach-opponent-modeling-and-exploitative-play), [ALLIN-22](https://linear.app/gavin-zhao/issue/ALLIN-22/prepare-the-first-supervised-dataset) |
| 6. Independent evaluation | Unseen match opponents and separate tests of knowledge, play and adaptation | [ALLIN-26](https://linear.app/gavin-zhao/issue/ALLIN-26/build-the-held-out-match-benchmark), [ALLIN-67](https://linear.app/gavin-zhao/issue/ALLIN-67/score-knowledge-execution-and-adaptation-independently) |
| 7. Supervised training and LoRA | A pilot adapter and comparisons of strategy and opponent training | [ALLIN-29](https://linear.app/gavin-zhao/issue/ALLIN-29/compare-untuned-qwen-with-a-supervised-lora-pilot), [ALLIN-73](https://linear.app/gavin-zhao/issue/ALLIN-73/isolate-the-effects-of-strategy-and-opponent-training) |
| 8. Adaptation and self-play | Memory experiments and a reinforcement-learning update | [ALLIN-33](https://linear.app/gavin-zhao/issue/ALLIN-33/find-out-whether-match-memory-improves-play), [ALLIN-36](https://linear.app/gavin-zhao/issue/ALLIN-36/run-the-first-reinforcement-learning-iteration) |
| 9. Iterative improvement | A tested correction, a release decision and a rollback procedure | [ALLIN-81](https://linear.app/gavin-zhao/issue/ALLIN-81/run-a-reproducible-improvement-cycle) |
| 10. Playable app | A play-money table with custom stacks, blinds, bet sizes and on-demand review | [ALLIN-39](https://linear.app/gavin-zhao/issue/ALLIN-39/ship-the-first-playable-table) |
