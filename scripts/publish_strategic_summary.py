"""Publish aggregate evidence after the complete strategic benchmark passes audit."""

import argparse
from collections import Counter
from pathlib import Path

from scripts.generate_strategic_benchmark import WORK, read
from scripts.postflop_engine import ROUNDS
from scripts.solve_preflop import write
from scripts.strategic_positions import digest
from scripts.validate_strategic_benchmark import lines, verify
from src.all_in.solvers.opensolver_client import ROOT, settings
from src.all_in.solvers.solution import grouped


def configuration(cfg):
    pre = cfg["preflop"]
    post = cfg["postflop"]
    future = cfg["future_streets"]
    quality = cfg["quality"]
    bb = cfg["big_blind"]

    def preflop_sizes(name):
        return pre[name].replace("allin", "all-in").replace("x", "×").replace(",", ", ")

    def bets(menu):
        return ", ".join(f"{pct}%" for pct in menu["bets_percent"]) + " of pot, or all-in"

    raises = ", ".join(f"{size}×" for size in post["raise_multiples"])
    return f"""## OpenSolver configuration

| Setting | Value |
| --- | --- |
| Solver | [{cfg['version']}]({cfg['source']}/tree/{cfg['revision']}) · revision `{cfg['revision'][:12]}` |
| Game | Heads-up no-limit Texas Hold’em cash, equal starting stacks |
| Blinds and costs | Small blind {bb//2} chips, big blind (BB) {bb} chips, ante {cfg['ante']}, rake {cfg['rake']} |
| Preflop board sample | {pre['flops']} weighted flops from the pinned OpenSolver subset |
| Starting ranges | All two-card combinations preflop. Later streets use the solved ranges after prior actions and card removal. |
| Preflop convergence target | {quality['preflop_bb_per_100']:g} BB per 100 hands ({quality['preflop_bb_per_100']*bb/100:g} chip per hand) |
| Postflop convergence target | {quality['postflop_pot_fraction']:.1%} of the pot at the start of the decision street |
| Strategy checks | Frequencies between 0 and 1, sum within {quality['frequency_tolerance']:g} of 1, finite EVs |
| Expected value (EV) | Direct values for solved actions and sizes. The scoring helper uses {cfg['ev']['method']} interpolation between adjacent sizes of the same action. |
| Resources per solver process | {cfg['threads']} threads, {cfg['memory_gib']} GiB tree estimate limit, {cfg['timeout_seconds']/3600:g}-hour timeout |

The convergence target limits the exploitability OpenSolver reports for the entire betting tree. For example, a postflop solve starting with 1,000 chips in the pot has a target of {1000*quality['postflop_pot_fraction']:g} chips. The validator allows 0.0005 chip for rounding in the printed result. Individual hand EVs can have different errors.

### Betting options

| Decision | Sizes available to the solver |
| --- | --- |
| Button open, in BB | {preflop_sizes('open_bb')} |
| Big blind raise after a limp, in BB | {preflop_sizes('iso_bb')} |
| Preflop three-bet | {preflop_sizes('three_bet')} |
| Preflop four-bet | {preflop_sizes('four_bet')} |
| Preflop five-bet | {preflop_sizes('five_bet')} |
| Bet on the current postflop street | {bets(post)} |
| Raise on the current postflop street | {raises} the bet, or all-in. After one non-all-in raise, a further raise must be all-in. |
| Bet on a later street | {bets(future)} |
| Raise on a later street | All-in only |

Check, call and fold are available wherever legal. Multipliers specify the **total** wager on the street. For example, a 3× raise facing a 200-chip bet makes the total 600 chips. The tree builder rounds amounts to whole chips, applies legal minimums and stack limits, and merges duplicate sizes.

### How far each solve looks ahead

| Decision street | Last street with betting | What happens next if both players stay in |
| --- | --- | --- |
| Preflop | {pre['depth'].title()} | Turn and river run out without betting |
| Flop | {post['depth']['flop'].title()} | River runs out without betting |
| Turn | {post['depth']['turn'].title()} | Showdown after river betting |
| River | {post['depth']['river'].title()} | Showdown when betting closes |

For example, a flop solve uses the expanded flop sizes and the smaller turn menu. A separate decision starting on the turn uses the expanded turn sizes and allows river betting. Expected values depend on these limits and the ranges entering each solve."""


def action_summary(work, coverage):
    """Count each decision once, using the same tie convention as the validator."""
    by_street = {street: Counter() for street in ROUNDS}
    trees = {street: set() for street in ROUNDS}
    flops = set()
    ties = 0
    inputs = lines(work / "inputs.jsonl")
    refs = lines(work / "references.jsonl")
    for item, ref in zip(inputs, refs, strict=True):
        table = item["turn"]["table"]
        street = table["street"]
        trees[street].add(ref["tree"])
        if street == "flop":
            flops.add(tuple(sorted(table["community_cards"])))
        probabilities = grouped(ref["strategy"])
        leader = max(probabilities, key=probabilities.get)
        if list(probabilities.values()).count(probabilities[leader]) > 1:
            ties += 1
        by_street[street][leader] += 1

    rows = []
    for action in ("fold", "check", "call", "bet", "raise"):
        counts = [by_street[street][action] for street in ROUNDS]
        total = sum(counts)
        if total != coverage["leading_action"][action]:
            raise ValueError(f"Action totals disagree for {action}.")
        cells = " | ".join(f"{n:,}" for n in counts)
        rows.append(f"| {action.title()} | {cells} | {total:,} | {total/len(inputs):.1%} |")
    return "\n".join(rows), ties, len(flops), {st: len(keys) for st, keys in trees.items()}


def hand_rows(coverage, postflop_count):
    made = coverage["made"]
    categories = ("high card", "one pair", "two pair", "three of a kind", "straight",
                  "flush", "full house", "four of a kind", "straight flush")
    return "\n".join(f"| {name.capitalize()} | {made.get(name, 0):,} | "
                     f"{made.get(name, 0)/postflop_count:.1%} |" for name in categories)


def publish(work, root):
    coverage = verify(work)
    private = read(work / "manifest.json")
    public = dict(private)
    public["positions"] = len(private["ordered_ids"])
    public["order_sha256"] = digest(public.pop("ordered_ids"))
    public["coverage_sha256"] = digest(coverage)
    directory = root / "benchmarks/strategic/v1"
    write(directory / "manifest.json", public)
    write(directory / "coverage.json", coverage)
    write_report(work, root, public, coverage)


def write_report(work, root, public, coverage):
    """Render the report from the verified manifest and aggregate results."""
    failures = Counter()
    for path in (work / "depths").glob("*/*.failed"):
        reason = read(path)["reason"]
        kind = ("memory" if "budget" in reason else "unconverged" if "Unconverged" in reason
                else "timeout" if "seconds" in reason else "other rejected solves")
        failures[kind] += 1
    rejected = Counter()
    for path in (work / "depths").glob("*/selection.jsonl"):
        for row in lines(path):
            rejected[row["reason"]] += row["candidates"]
    report = root / "reports/strategic_benchmark_v1.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    cfg = settings()
    plan = public["plan"]
    stacks = coverage["stack_by_street"]
    checks = coverage["river_ev_checks_by_stack"]
    total = public["positions"]
    per_seat = plan["per_depth_street"] // 2
    totals = Counter()
    rows = []
    for depth, streets in stacks.items():
        totals.update(streets)
        cells = " | ".join(f"{streets[st]:,}" for st in ROUNDS)
        rows.append(f"| {depth} BB | {cells} | {sum(streets.values()):,} | {checks[depth]} |")
    all_streets = " | ".join(f"{totals[st]:,}" for st in ROUNDS)
    rows.append(f"| **All stacks** | {all_streets} | **{total:,}** | **{coverage['river_ev_checks']}** |")
    actions, ties, flops, trees = action_summary(work, coverage)
    postflop_count = total - totals["preflop"]
    made = coverage["made"]
    texture = coverage["texture"]
    situations = coverage["situation"]
    cpu = coverage["cpu_seconds"]
    peaks = coverage["peak_working_set_mib"]
    total_cpu = sum(cpu.values())
    resources = "\n".join(
        f"| {st.title()} | {trees[st]} | {cpu[st]:,.1f} | {cpu[st]/total_cpu:.2%} | {peaks[st]:,.1f} |"
        for st in ROUNDS
    )
    fail_counts = ", ".join(f"{kind} {n:,}" for kind, n in sorted(failures.items()))
    failure_summary = (f"Rejected solves included {fail_counts}." if failures
                       else "The run recorded no rejected solves.")
    gib = sum(p.stat().st_size for p in work.rglob("*") if p.is_file()) / 1024**3
    report.write_text(
        f"""# Strategic benchmark v1

**{total:,} held-out decisions** from **{coverage['trees']} OpenSolver trees** form a common test for the OpenAI baseline and future Qwen models. Each decision pairs the information available to a player with a private reference strategy for that player's exact cards. Generation and validation ran locally with **$0 in model API costs**.

[Configuration](#opensolver-configuration) · [Sampling](#how-positions-were-selected) · [Coverage](#what-the-solver-preferred) · [Validation](#validation-results) · [Compute](#compute-and-storage) · [Reproduction](#reproducing-the-report)

## Benchmark design

Each stack and street combination contains **{per_seat} button decisions and {per_seat} big blind decisions**. The last column counts river spots in which the acting player could legally call, regardless of which action the solver preferred.

| Starting stack | Preflop | Flop | Turn | River | Total | River calls checked |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
{chr(10).join(rows)}

Each case starts on hand one of a match. The model sees its hole cards, public board, pot, stacks, commitments, legal actions and the complete visible betting history. Prior match history is empty. The benchmark measures decisions in isolation. Evaluating adaptation to an opponent requires repeated hands.

{configuration(cfg)}

## How positions were selected

1. **Solve preflop at each depth.** Both seats start with full ranges. The {cfg['preflop']['flops']} weighted flops approximate possible boards inside each preflop solve.
2. **Choose betting lines and boards.** The generator cycles through preflop lines grouped by raise count, samples from the three highest-weight eligible lines in each group, and draws five cards without replacement. The frozen flop positions span **{flops} distinct flops**. Several positions share a board and differ in private cards or betting history.
3. **Carry ranges forward.** For each observed action, hands that take that action more often receive more weight. After the closing check or call, the next street starts from those conditional ranges. Public cards remove conflicting holdings.
4. **Balance the sample.** The generator alternates seats and samples across decision points and hand strengths. Each postflop tree contributes at most {plan['positions_per_postflop_tree']} positions. Mixed strategies remain eligible.
5. **Freeze the order.** Seed `{plan['seed']}` controls selection and shuffling. Each successive block of {len(stacks)*len(ROUNDS)} positions contains one decision from every stack and street combination. This lets different models use the same balanced subset.

The sample deliberately includes rare hands and betting lines. Its percentages describe this test set. Shared boards and betting lines also mean that the {total:,} decisions are correlated.

## What the solver preferred

For each position, the report adds the probabilities of all sizes of the same action and counts the action with the highest combined probability. In {ties} exact ties, the first leading action in solver order gets the count so each position appears once. The private reference retains every size, frequency and expected value (EV).

| Leading action | Preflop | Flop | Turn | River | Total | Share of all decisions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
{actions}

An opening preflop wager above the big blind counts as a raise. An all-in keeps its underlying action type, which can be a call, bet or raise. In **{situations['facing all-in']:,}** positions, calling would commit the player's entire remaining stack.

### Hand strength and board texture

The {totals['preflop']:,} preflop decisions include {made['pocket pair']:,} pocket pairs, {made['high cards']:,} unpaired hands with a queen or higher and {made['lower cards']:,} other unpaired hands. Postflop, PokerKit ranks the best five-card hand available at the decision point, including combinations made entirely on the board.

| Made hand | Postflop decisions | Share of {postflop_count:,} |
| --- | ---: | ---: |
{hand_rows(coverage, postflop_count)}

The following counts use the first three community cards for every postflop decision, including turn and river spots. Each row describes the same {postflop_count:,} decisions from a different angle.

| Flop feature | Decision counts |
| --- | --- |
| Suits | {texture['rainbow']:,} rainbow, {texture['two-tone']:,} two-tone, {texture['monotone']:,} monotone |
| Repeated ranks | {texture['paired']:,} with a repeated rank, {texture['unpaired']:,} with three distinct ranks |
| Rank spread, ace high | {texture['connected']:,} with highest and lowest ranks at most four apart, {texture['spread']:,} farther apart |

## Validation results

| Check | Result |
| --- | --- |
| Identity and replay | All {total:,} unique IDs matched one player input and one private reference. PokerKit replayed each decision and verified the acting seat, cards, pot, stacks and legal actions. |
| Card removal | Every retained hand had positive reach and at least one compatible opponent holding with positive weight. |
| Solver output | All {coverage['trees']} retained trees passed convergence and payoff checks. The two root EVs summed to zero preflop and to the street’s starting pot postflop, within 0.02 chip. |
| River call EV | All {coverage['river_ev_checks']} legal river calls passed. The largest absolute difference was **{coverage['max_river_ev_error_chips']:.4f} chip** against a 0.02-chip tolerance. |

A river call ends the betting, so its EV can be checked independently. The audit enumerated compatible opponent hands, weighted each showdown by the opponent's range, split ties evenly and subtracted the caller's total investment on the river. This checks the payoff calculation given the reference range. Earlier streets depend on future betting and runouts.

Selection skipped {rejected['duplicate or reserved']:,} duplicate or reserved candidates and {rejected['no compatible opponent']:,} with no compatible opponent hand. The duplicate check treats suit permutations, reordered hole cards or flop cards, and equivalent chip scales as the same decision. The generator took the next eligible hand in the seeded order to fill each quota. {failure_summary}

## Using the references to score a model

The model can choose any legal whole-chip wager. Action agreement uses the combined probabilities above. **EV loss** also accounts for size and equals the best available EV minus the EV of the chosen move at that decision. Divide the loss in chips by {cfg['big_blind']} to express it in BB, or by the current pot and multiply by 100 to express it as a percentage of the pot.

The [EV helper](../src/all_in/solvers/ev.py) uses the saved EV for an exact match. For a wager between two sizes of the same action, it estimates EV by linear interpolation. Outside those bounds it returns an unavailable value. Model reports should give the coverage of direct, interpolated and unavailable values so readers can judge how much of the comparison relies on estimates.

## Compute and storage

| Starting street | Trees | CPU seconds | Share of CPU time | Peak memory per process (MiB) |
| --- | ---: | ---: | ---: | ---: |
{resources}

The accepted trees used **{total_cpu/3600:.1f} CPU-hours** in total. CPU time adds work across threads, including reused solves. Parallel execution can make elapsed time shorter. Peak memory is the largest working set observed for one process on each street. The local benchmark directory occupies about {gib:.2f} GiB.

## Reproducing the report

With the [project environment](../README.md#quick-start) active and the private bundle in `runs/strategic-v1/`, run the following from the repository root. The command validates the frozen inputs, references and saved trees before publishing aggregate results.

```sh
python -m scripts.publish_strategic_summary
```

- [Benchmark guide](../benchmarks/strategic/v1/README.md) · [OpenSolver setup](../docs/solver-integration.md) · [Solver settings](../configs/opensolver.json) · [Sampling plan](../configs/strategic_benchmark_v1.json)
- [Manifest](../benchmarks/strategic/v1/manifest.json) records the solver version, seed and SHA-256 hashes for the solver binary, flop subset, configuration, ordered IDs, player inputs, references and coverage.
- [Coverage data](../benchmarks/strategic/v1/coverage.json) includes additional counts by seat, draw, betting situation and pot type.

Only the player-visible turn goes to the model. Keep the hand-to-reference mapping and solver outputs private. Exclude frozen positions and equivalent suit permutations or chip-scaled variants from training and tuning.
""", encoding="utf-8")
    print(f"Wrote {report}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=WORK)
    args = parser.parse_args()
    publish(args.output, ROOT)
