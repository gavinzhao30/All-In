# All In

All In is a project to train a language model to play **heads-up no-limit Texas Hold’em**. In this two-player cash game, the model will choose every action and bet size, adapt to the opponent’s play during a match, and explain individual decisions on request.

The main research question is whether training a model on poker decisions and then letting it play simulated matches improves its results against unfamiliar opponents. A second question is how much the model gains from remembering earlier hands.

**Available today.** You can set up Python and [inspect a complete turn input](docs/turn-input.md). The simulator, trained player, evaluation tools, and play-money app are planned. The [Linear project](https://linear.app/gavin-zhao/project/all-in-0788263481e4) tracks progress.

[Quick start](#quick-start) · [Gameplay](#how-a-match-will-work) · [Training](#how-the-model-will-learn) · [Evaluation](#how-we-will-measure-progress) · [Repository layout](#repository-layout) · [Roadmap](#roadmap)

## Quick start

You’ll need **Git**, access to this private GitHub repository, and **Python 3.14** with the `venv` module. The setup below uses only the Python standard library. Creating the virtual environment installs pip, and there are currently no third-party dependencies to install. You can run these checks without a GPU or an API key.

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

## How a match will work

The player sets both starting stacks and the blinds, the two mandatory bets that start each hand. The blinds stay fixed throughout the match.

Each player receives two private cards. They can bet before any shared cards appear, then again as the dealer reveals three cards (the flop), a fourth (the turn), and a fifth (the river). A fold gives the pot to the other player. If both players reach showdown, the best five-card hand wins, with ties splitting the pot.

After each hand, both players keep their balances and the dealer button moves to the other seat. The match ends when a player runs out of chips or the configured hand limit is reached.

Three components will handle each turn.

1. **PokerKit** is the rules engine. It deals cards, tracks the pot and stacks, determines legal actions and bet sizes, and awards the pot.
2. **The match runner** builds a JSON snapshot of the acting player’s view. It includes that player’s two cards, the public board, betting history, chip counts, amount to call, and legal sizing limits.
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

For a separate example, see the [flop decision in JSON](examples/turn-input/flop-facing-bet.json) and [the chip calculations](docs/turn-input.md#reconstruct-the-hand).

### Memory and explanations

The model will have access to the full visible history of the current match, including previous bets, results, and cards revealed at showdown. A new match starts with empty history. The runner keeps a separate private replay log so that unrevealed cards and future events stay out of the model’s input.

During play, the model returns just its decision. After a hand, the player can select **Explain this play** to review an action. The explanation uses the saved information available at that turn. For example, an explanation of a flop bet can discuss an opponent’s earlier raises, but it cannot use the river card or the eventual winner.

## How the model will learn

We’ll start with **Qwen3.5-4B**, a pretrained language model, and measure how it plays before training it on poker. We’ll also run a separate OpenAI model on the same fixed decisions as a baseline.

Training examples will come from expert decisions and worked hands we can verify. Each batch will record its source, permitted use, and how the target decisions were chosen. For situations with several good actions, the examples can reflect how often a strategy chooses each one.

1. **Supervised fine-tuning.** Teach the model to choose actions and bet sizes from examples. Separate examples teach it to explain a play when asked. Low-rank adaptation (LoRA) keeps the base model frozen and trains a small set of additional weights called an adapter.
2. **Match memory experiment.** Play matched sessions with and without access to earlier hands. This tests whether the same model can adapt during a match using the information in its input.
3. **Reinforcement learning.** Use chip gains and losses from simulated play as feedback. Train against scripted opponents and frozen copies of earlier models, then evaluate the new version against opponents reserved for testing.

### What the training examples will teach

**Expected value and pot odds.** On the river, suppose the pot is 150 chips including the opponent’s bet and it costs 50 to call. Assuming no ties and no fee taken from the pot, a call breaks even when it wins 50 / (150 + 50) = **25%** of the time. If the player wins 30% of the time, the expected gain from calling is 0.30 × 150 − 0.70 × 50 = **10 chips**. Folding earns zero from this point forward.

**Mixed strategies and Nash equilibrium.** A player might bet 60% of the time and check 40% of the time in the same situation. That is a mixed strategy. At a Nash equilibrium, neither player can improve their expected return by changing only their own strategy. Training examples will show why mixing actions can make a strategy harder to exploit.

**Exploitative play.** The model can adjust its strategy to take advantage of an opponent’s tendencies. For example, give it the same river decision with two different match histories. One opponent has repeatedly shown bluffs, while the other has mostly shown strong hands. This tests whether the model uses the strength of the evidence to decide if its chance of winning clears the 25% threshold.

## How we will measure progress

### Fixed decisions

We’ll reserve 100 positions from before and after the flop. A 10-position pilot will measure the cost and response time of an OpenAI model before we run the remaining 90 positions. The original and trained Qwen models will face the same decisions.

Every response can be checked for legality. We’ll score strategic quality only where a trusted strategy reference exists. The OpenAI responses provide a comparison point for those scores.

### Full matches

We’ll play the same deals with seats swapped against unfamiliar opponents at multiple stack depths. The pool will include opponents that fold, call, or bluff too often. To measure adaptation, we’ll compare performance early and late in a match, including against an opponent that changes strategy.

The main match metric is **big blinds won per 100 hands (bb/100)**. For example, winning 30 chips over 100 hands with a big blind of 10 gives +3 bb/100. We’ll report confidence intervals using whole matched sessions to account for the fact that decisions within a match share history.

We’ll also track illegal first attempts, failed turns, and time per decision. A legal action can still be strategically weak. Comparing these measures helps distinguish better poker play from better response formatting.

Benchmark positions, held-out matches, and evaluation opponents stay separate from training. Each comparison will record the model revision, prompt, generation settings, opponent versions, and deal seeds so the run can be repeated.

## Repository layout

The [turn input guide](docs/turn-input.md) explains the [JSON Schema](schemas/turn-input.schema.json) and [sample hand](examples/turn-input/flop-facing-bet.json). The following directories are **planned**.

| Path | Purpose |
| --- | --- |
| `src/all_in/` | PokerKit simulator, model interface, training code, and evaluation tools |
| `data/raw/` | Original hand histories and source datasets |
| `data/processed/` | Prepared examples, with training and evaluation sets kept separate |
| `runs/` | Settings, match logs, metrics, and reports for each experiment |
| `checkpoints/` | Saved model weights and LoRA adapters |

Git ignores the local data, runs, and checkpoints listed above. Keep credentials in a local `.env` file and use only placeholder values in shared examples.

### Recording a run

To tie an experiment to the code that produced it, run these commands before starting.

```sh
git status --short
git rev-parse HEAD
```

A clean checkout prints nothing for the first command. Record the second command’s commit ID with the dataset version and run settings. If the first command lists changes, the commit ID alone won’t capture those edits.

## Roadmap

| Milestone | Deliverable | Linear |
| --- | --- | --- |
| 1. Project setup | A shared repository and reproducible Python setup | [ALLIN-1](https://linear.app/gavin-zhao/issue/ALLIN-1/set-up-the-project-repo) |
| 2. Model interface | A common format for observations, actions, and bet sizes | [ALLIN-4](https://linear.app/gavin-zhao/issue/ALLIN-4/define-one-format-for-poker-decisions) |
| 3. OpenAI baseline | A reusable set of 100 decisions with recorded results | [ALLIN-8](https://linear.app/gavin-zhao/issue/ALLIN-8/save-a-reusable-100-position-baseline) |
| 4. PokerKit simulator | A working hand, replayable matches, and a model-controlled seat | [ALLIN-13](https://linear.app/gavin-zhao/issue/ALLIN-13/run-a-single-heads-up-cash-game-hand), [ALLIN-16](https://linear.app/gavin-zhao/issue/ALLIN-16/run-and-replay-a-full-match), [ALLIN-19](https://linear.app/gavin-zhao/issue/ALLIN-19/connect-an-llm-player) |
| 5. Data and benchmark | Verified training examples and a held-out match benchmark | [ALLIN-22](https://linear.app/gavin-zhao/issue/ALLIN-22/prepare-the-first-supervised-dataset), [ALLIN-26](https://linear.app/gavin-zhao/issue/ALLIN-26/build-the-held-out-match-benchmark) |
| 6. First fine-tune | A comparison of the original model and the LoRA adapter | [ALLIN-29](https://linear.app/gavin-zhao/issue/ALLIN-29/measure-the-effect-of-supervised-lora) |
| 7. Adaptation and self-play | Evidence on the effects of memory and reinforcement learning | [ALLIN-33](https://linear.app/gavin-zhao/issue/ALLIN-33/find-out-whether-match-memory-improves-play), [ALLIN-36](https://linear.app/gavin-zhao/issue/ALLIN-36/run-the-first-reinforcement-learning-iteration) |
| 8. Playable app | A play-money table with custom betting and on-demand hand review | [ALLIN-39](https://linear.app/gavin-zhao/issue/ALLIN-39/ship-the-first-playable-table) |
