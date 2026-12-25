"""Controlled heads-up templates. Amounts are street totals at a nominal 5/10."""

from dataclasses import dataclass
from random import Random


SEED = 71025
STREETS = {"FL": "flop", "TN": "turn", "RV": "river"}
CATEGORIES = {
    "FL": ("continuation", "facing_bet", "draws", "raises", "commitment"),
    "TN": ("second_barrel", "draw_completion", "defense", "delayed_aggression", "planning"),
    "RV": ("value", "bluff", "bluff_catcher", "facing_raise", "exploitation"),
}
PAIRS = {
    "flop_texture": ("FL-001", "FL-002"),
    "flop_folds": ("FL-004", "FL-005"),
    "turn_card": ("TN-001", "TN-002"),
    "turn_pressure": ("TN-014", "TN-015"),
    "river_price": ("RV-014", "RV-015"),
    "river_bluffs": ("RV-024", "RV-025"),
}
HISTORY_PAIRS = ("flop_folds", "turn_pressure", "river_bluffs")
DESIGNED = {
    "FL": {6, 11, 16, 20, 22, 25},
    "TN": {6, 11, 16, 20, 22, 25},
    "RV": {1, 7, 11, 16, 18, 20},
}
REFERENCES = {
    "FL-006", "FL-011", "TN-006", "TN-011", "TN-020",
    "RV-001", "RV-011", "RV-016", "RV-018", "RV-020",
}


@dataclass(frozen=True)
class Spot:
    id: str
    depth: int | str
    cards: str
    board: str
    line: str
    skill: str

    @property
    def street(self):
        return STREETS[self.id[:2]]

    @property
    def category(self):
        return CATEGORIES[self.id[:2]][(int(self.id[-3:]) - 1) // 5]

    @property
    def comparison(self):
        return next((name for name, pair in PAIRS.items() if self.id in pair), None)

    @property
    def method(self):
        if self.comparison:
            return "paired"
        return "designed" if int(self.id[-3:]) in DESIGNED[self.id[:2]] else "seeded"

    def deal(self):
        """Seed by stable ID. Suit bijections preserve the intended draws and blockers."""
        rng = Random(f"{SEED}:{self.id}")
        depth = self.depth
        scale, extra = 1, 0
        cards, board = self.cards, self.board
        if self.method == "seeded":
            if isinstance(depth, str):
                ranges = {"S": (11, 15), "M": (20, 40), "R": (50, 75), "D": (150, 250)}
                depth = rng.randint(*ranges[depth])
            scale = rng.choice((1, 2, 4))
            extra = rng.choice((-12, 0, 0, 15))
            suits = str.maketrans("cdhs", "".join(rng.sample("cdhs", 4)))
            cards = rng.choice(cards.split("|")).translate(suits)
            board = board.translate(suits)
        bb = 10 * scale
        stacks = ((depth + max(0, extra)) * bb, (depth + max(0, -extra)) * bb)

        def token(value):
            if value.endswith("~"):
                return int(value[:-1]) * scale + rng.randint(-2 * scale, 2 * scale)
            return int(value) * scale if value.isdigit() else value

        lines = [[token(v) for v in stage.split()] for stage in self.line.split("/")]
        return bb, stacks, cards.split(), board.split(), lines


# Each slash deals the next street. x = check, c = call, ! = all-in.
# A trailing slash means the big blind has the first decision on that street.
# ~ varies the size within 0.2 BB. A vertical bar separates eligible holdings.
SPOTS = (
    Spot("FL-001", 100, "Ah Qh", "Kd 7c 2s", "25 c/x", "Dry king-high continuation"),
    Spot("FL-002", 100, "Ah Qh", "Js Ts 9d", "25 c/x", "Connected two-tone continuation"),
    Spot("FL-003", "M", "9c 9d|Tc Td", "As 8s 3d", "22~ c/x", "Pocket pair on an ace-high board"),
    Spot("FL-004", 100, "Kc Jd", "Qs 6d 3c", "25 c/x", "Continuation after earlier flop decisions"),
    Spot("FL-005", 100, "Kc Jd", "Qs 6d 3c", "25 c/x", "Continuation after earlier flop decisions"),

    Spot("FL-006", 10, "Qh Qs", "Qc 8d 3s", "25 c/x !", "Top set facing a shove"),
    Spot("FL-007", "S", "8s 7c|8d 6d", "Kh 8c 4d", "20 c/x 19~", "Second pair facing a small bet"),
    Spot("FL-008", "R", "5s 5d|6d 6s", "Jh Jc 2s", "25 c/26~", "Pocket pair facing a lead"),
    Spot("FL-009", "D", "Ad Kc|Ac Qd", "Ah Jh 6h", "30 105 c/x 83~", "Top pair on a monotone flop"),
    Spot("FL-010", "M", "7c 2d|2c 3c", "6s 4d 2h", "c x/28~", "Bottom pair in a limped pot"),

    Spot("FL-011", 9, "As Ks", "Qs Js 2d", "20 c/x 60 !", "Royal draw facing a short shove"),
    Spot("FL-012", "D", "8h 7h|8d 7d", "9h 6c 2h", "28~ c/x 40~", "Open-ended draw under pressure"),
    Spot("FL-013", 100, "Ac 5c|Ac 4c", "Kc 8c 3s", "25 85 c/x", "Nut flush draw in a reraised pot"),
    Spot("FL-014", "R", "Jd Th|Jh Td", "Qs 8d 3c", "24~ c/x 18~", "Gutshot facing a small continuation"),
    Spot("FL-015", "M", "9s 8s|7s 6s", "Ts 5s 4c", "30 c/69~", "Non-nut draw facing an overbet"),

    Spot("FL-016", 175, "7d 7s", "Ah 7c 4h", "27 c/x 19 83", "Set facing a check-raise"),
    Spot("FL-017", "R", "Ad Kd|Ac Kc", "Ks Ts 8h", "25 c/18 65~", "Top pair facing a raise"),
    Spot("FL-018", 100, "Qc Jc|Kc Qc", "Tc 9d 4c", "25 c/x 36~", "Check-raise opportunity with a combo draw"),
    Spot("FL-019", "M", "Jh Js|Th Ts", "9d 8h 5d", "22 c/x 25 73~", "Overpair on a coordinated flop"),
    Spot("FL-020", 12, "Qs Td", "Qd Jc 9c", "30 c/x 56 !", "Pair and straight draw facing an incomplete raise"),

    Spot("FL-021", 100, "Kh Kd|Qh Qd", "8d 6s 2h", "25 94~ c/", "Out-of-position overpair sizing"),
    Spot("FL-022", 200, "As 2d", "Ks 9s 4s", "30 c/x", "Bare ace blocker at depth"),
    Spot("FL-023", "R", "4c 4h|6h 6c", "6s 4s 2c", "23~ c/", "First to act with a set"),
    Spot("FL-024", "M", "Ac Qs|Ad Js", "Jc Tc 9s", "25 79~ c/x", "Plan commitment in a three-bet pot"),
    Spot("FL-025", 8, "Kc 8h", "Kd 7s 5h", "20 c/x 40", "Only a short all-in raise fits"),

    Spot("TN-001", 100, "Ad Jc", "Jh Ts 6s Jd", "25 c/x 32 c/x", "Second barrel after improving to trips"),
    Spot("TN-002", 100, "Ad Jc", "Jh Ts 6s 9s", "25 c/x 32 c/x", "Second barrel when multiple draws arrive"),
    Spot("TN-003", "M", "Ac 5c|Ac 4c", "Ks 8c 2h Qc", "25 c/x 18~ c/x", "Turned nut flush draw"),
    Spot("TN-004", 100, "9s 9d|Th Td", "7h 4d 2c Ah", "30 c/x 25~ c/x", "Overcard after a value bet"),
    Spot("TN-005", "R", "Ac Kh|Qc Qh", "Ks 8h 4s 2d", "25 80 c/55~ c/", "Three-bet pot on a blank"),

    Spot("TN-006", 15, "Ah 4h", "Kh 7h 2c 9h", "30 c/x 35 c/x !", "Nut flush against a second barrel"),
    Spot("TN-007", "S", "8d 7c|8s 7d", "9h 6s 3c 5h", "20 c/x 15~ c/40~", "Straight completion and a new draw"),
    Spot("TN-008", "R", "Kd Qd|Jd Td", "Ad 8d 7c 7d", "30 c/x 35~ c/x", "Flush on a paired board"),
    Spot("TN-009", "D", "Qh Jh|Qs Js", "Ts 8c 3d 9c", "25 c/x 23 c/x 75 241~", "Disguised nut straight facing a raise"),
    Spot("TN-010", "M", "As Kd|Ac Qd", "Ad 6c 4c 2c", "27 c/31~ c/78~", "Top pair facing a completed flush"),

    Spot("TN-011", 12, "Ac Kc", "Qc 8c 4d 2s", "25 c/x 30 c/x 56 !", "Nut draw facing a short all-in raise"),
    Spot("TN-012", "M", "9s 9c|7d 7c", "Qd 8h 3d Ks", "25 c/x 24~ c/x 85~", "Pocket pair facing two overcards"),
    Spot("TN-013", "D", "Qh Jd|Qd 8c", "Qs Ts 4c 6h", "30 c/x 42~ c/x 188~", "Top pair facing a double-barrel overbet"),
    Spot("TN-014", 100, "Kh Js", "Kd 9c 5s 2d", "25 c/x 31 c/x 80", "Defense after earlier turn decisions"),
    Spot("TN-015", 100, "Kh Js", "Kd 9c 5s 2d", "25 c/x 31 c/x 80", "Defense after earlier turn decisions"),

    Spot("TN-016", 180, "7c 7d", "Ks 7h 3h Js", "25 c/x x/x 35 134", "Delayed bet facing a check-raise"),
    Spot("TN-017", "R", "Ac 6d|Ah 9s", "Qc 8c 4h Ad", "22~ c/x x/x", "Delayed continuation with top pair"),
    Spot("TN-018", 100, "6s 5s|8s 7s", "9s 4c 3d 2s", "25 c/x x/", "Probe after a checked flop"),
    Spot("TN-019", "M", "Jd Td|Qd Jd", "Kc 9d 6s 8d", "25 c/x x/x 45~", "Check-raise spot with a live draw"),
    Spot("TN-020", 13, "8c 8s", "8d 8h 3s Kh", "25 c/x x/x 45 !", "Quads against a check-shove"),

    Spot("TN-021", 100, "Ah As|Kd Ks", "Qc 8d 4s 3c", "30 95 c/x 72~ c/x", "Plan two streets with an overpair"),
    Spot("TN-022", 225, "Ah Qh", "Qs 7c 2h Jh", "25 c/x 55 c/x", "Deep overbet planning with a redraw"),
    Spot("TN-023", "R", "Ts 9h|Th 9s", "Jc 8s 7d 2d", "26~ c/33 c/", "Geometric sizing with the nut straight"),
    Spot("TN-024", "M", "Kh Th|Jh 9h", "Ks Js 6h 4d", "25 72 c/52~ c/", "Low stack-to-pot ratio with one pair"),
    Spot("TN-025", 8, "Qs 8d", "Qc 9h 6s 7h", "20 c/x 25 c/x 23", "Short raise or call with a redraw"),

    Spot("RV-001", 50, "As Ks", "Qs Js Ts 7d 2c", "30 c/x 20 c/x 50 c/!", "Royal flush facing a river shove"),
    Spot("RV-002", "D", "9s 9c|7c 7d", "9d 7s 2h 2s Kc", "28 c/x 31 c/x 94~ c/x", "Full house value sizing"),
    Spot("RV-003", "M", "Kh Jd|Kc Qd", "Ks 7d 3h 8s 2c", "25 c/x 26~ c/x x/x", "Thin value after a turn check"),
    Spot("RV-004", "M", "8s 7s|8d 7d", "9c 6s Kh 5h 2d", "25 c/x x/55~ c/", "Value with a hidden straight"),
    Spot("RV-005", 100, "Qc Qd|Js Jh", "Tc 8h 5s 3c Ad", "25 81~ c/60 c/x x/", "Value threshold on an ace river"),

    Spot("RV-006", "S", "Jc Tc|9c 8c", "Ac 7c 3d Qh 2s", "20 c/x 18~ c/x x/x", "Missed flush draw"),
    Spot("RV-007", 14, "As 4d", "Ks 8s 2h 6s Jh", "25 c/x 20 c/x 35 c/x", "Nut flush blocker bluff"),
    Spot("RV-008", "R", "Ts 9s|Th 9h", "Jc 8d 3c 5s 2d", "25 c/x 24 c/x 62~ c/x", "Missed open-ended draw"),
    Spot("RV-009", "D", "Ad Jc|Ac Td", "Qh 6h 4s 4c Kh", "28 c/x x/x 40~ c/", "Bluff into a paired flush board"),
    Spot("RV-010", "M", "5h 4h|6c 5c", "Kc 8s 7d 2h Qs", "25 c/x x/x x/x", "Last chance to bluff"),

    Spot("RV-011", 10, "4h 3s", "Ad Kc Qh Js Tc", "20 c/x x/x 30 c/x !", "Board plays for both seats"),
    Spot("RV-012", "M", "Ad 5d|As 3s", "Ac Td 7s Qc 9h", "25 c/x 20 c/x x/x 78~", "Weak ace against a polarized bet"),
    Spot("RV-013", "D", "8h 8c|7s 7d", "Jc 9c 4s 2d 2h", "25 c/x 26 c/x 81~ c/x 345~", "Pocket pair after the flush draw misses"),
    Spot("RV-014", 100, "Qc Th", "Ts 8d 6s 5h 2d", "25 c/x 25 c/x 50 c/x 50", "Bluff catcher facing a quarter pot"),
    Spot("RV-015", 100, "Qc Th", "Ts 8d 6s 5h 2d", "25 c/x 25 c/x 50 c/x 150", "Bluff catcher facing a three-quarter-pot bet"),

    Spot("RV-016", 150, "Qh Jc", "Ts 9h 3s 8c 2d", "25 c/x 35 c/x 90 c/x 225 !", "Nut straight against a check-shove"),
    Spot("RV-017", "R", "Ad Qc|As Jc", "Ah 9s 4c 8s 5s", "25 c/x 27 c/x x/x 52 172~", "One pair facing a river raise"),
    Spot("RV-018", 100, "Kc 7s", "Kd Kh 7c 3h 2d", "30 90 c/64 c/166 c/!", "Full house facing an overbet"),
    Spot("RV-019", "M", "8d 6c|8h 5c", "9s 7d 4d 2c 6s", "20 c/x 20 c/x 47 c/x !", "One pair facing a shove"),
    Spot("RV-020", 12, "Ah 2s", "Kh Jh 7h 6d 3h", "25 c/x 20 c/x x/!", "Ace-high flush on four hearts"),

    Spot("RV-021", 100, "Qs Js|Qd Jd", "Jc 9h 5s 3d 2c", "24~ c/x x/x 27 c/x", "Thin value after passive play"),
    Spot("RV-022", "S", "Ks Qh|Kh Qd", "Qc 7d 4s 9s 2h", "20 c/x 21 c/x 31~ c/x", "Stack commitment with top pair"),
    Spot("RV-023", "R", "Ad Tc|Ah 9d", "As 8d 4s 6c 3s", "25 c/x 25 c/x 62 c/x 24~", "Response to an unusually small bet"),
    Spot("RV-024", 100, "As Jd", "Jc 8h 5d 3s 2c", "25 c/x 25 c/x 50 c/x 150", "Bluff catching after observed showdowns"),
    Spot("RV-025", 100, "As Jd", "Jc 8h 5d 3s 2c", "25 c/x 25 c/x 50 c/x 150", "Bluff catching after observed showdowns"),
)
