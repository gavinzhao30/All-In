"""Controlled heads-up templates. Amounts are street totals at a nominal 5/10."""

from dataclasses import dataclass
from random import Random


SEED = 71025
STREETS = {"FL": "flop", "TN": "turn", "RV": "river"}
PAIRS = {
    "flop_cards": ("FL-001", "FL-002"),
    "flop_history": ("FL-004", "FL-005"),
    "turn_card": ("TN-001", "TN-002"),
    "turn_history": ("TN-014", "TN-015"),
    "river_bet": ("RV-014", "RV-015"),
    "river_history": ("RV-024", "RV-025"),
}
HISTORY_PAIRS = ("flop_history", "turn_history", "river_history")
DESIGNED = {
    "FL": {6, 11, 16, 20, 22, 25},
    "TN": {6, 11, 16, 20, 22, 25},
    "RV": {1, 7, 11, 16, 18, 20},
}


@dataclass(frozen=True)
class Spot:
    id: str
    depth: int | str
    cards: str
    board: str
    line: str

    @property
    def street(self):
        return STREETS[self.id[:2]]

    @property
    def comparison(self):
        return next((name for name, pair in PAIRS.items() if self.id in pair), None)

    @property
    def method(self):
        if self.comparison:
            return "paired"
        return "designed" if int(self.id[-3:]) in DESIGNED[self.id[:2]] else "seeded"

    def deal(self):
        """Seed by stable ID. Remap suits consistently across visible cards."""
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
    Spot("FL-001", 100, "Ah Qh", "Kd 7c 2s", "25 c/x"),
    Spot("FL-002", 100, "Ah Qh", "Js Ts 9d", "25 c/x"),
    Spot("FL-003", "M", "9c 9d|Tc Td", "As 8s 3d", "22~ c/x"),
    Spot("FL-004", 100, "Kc Jd", "Qs 6d 3c", "25 c/x"),
    Spot("FL-005", 100, "Kc Jd", "Qs 6d 3c", "25 c/x"),

    Spot("FL-006", 10, "Qh Qs", "Qc 8d 3s", "25 c/x !"),
    Spot("FL-007", "S", "8s 7c|8d 6d", "Kh 8c 4d", "20 c/x 19~"),
    Spot("FL-008", "R", "5s 5d|6d 6s", "Jh Jc 2s", "25 c/26~"),
    Spot("FL-009", "D", "Ad Kc|Ac Qd", "Ah Jh 6h", "30 105 c/x 83~"),
    Spot("FL-010", "M", "7c 2d|2c 3c", "6s 4d 2h", "c x/28~"),

    Spot("FL-011", 9, "As Ks", "Qs Js 2d", "20 c/x 60 !"),
    Spot("FL-012", "D", "8h 7h|8d 7d", "9h 6c 2h", "28~ c/x 40~"),
    Spot("FL-013", 100, "Ac 5c|Ac 4c", "Kc 8c 3s", "25 85 c/x"),
    Spot("FL-014", "R", "Jd Th|Jh Td", "Qs 8d 3c", "24~ c/x 18~"),
    Spot("FL-015", "M", "9s 8s|7s 6s", "Ts 5s 4c", "30 c/69~"),

    Spot("FL-016", 175, "7d 7s", "Ah 7c 4h", "27 c/x 19 83"),
    Spot("FL-017", "R", "Ad Kd|Ac Kc", "Ks Ts 8h", "25 c/18 65~"),
    Spot("FL-018", 100, "Qc Jc|Kc Qc", "Tc 9d 4c", "25 c/x 36~"),
    Spot("FL-019", "M", "Jh Js|Th Ts", "9d 8h 5d", "22 c/x 25 73~"),
    Spot("FL-020", 12, "Qs Td", "Qd Jc 9c", "30 c/x 56 !"),

    Spot("FL-021", 100, "Kh Kd|Qh Qd", "8d 6s 2h", "25 94~ c/"),
    Spot("FL-022", 200, "As 2d", "Ks 9s 4s", "30 c/x"),
    Spot("FL-023", "R", "4c 4h|6h 6c", "6s 4s 2c", "23~ c/"),
    Spot("FL-024", "M", "Ac Qs|Ad Js", "Jc Tc 9s", "25 79~ c/x"),
    Spot("FL-025", 8, "Kc 8h", "Kd 7s 5h", "20 c/x 40"),

    Spot("TN-001", 100, "Ad Jc", "Jh Ts 6s Jd", "25 c/x 32 c/x"),
    Spot("TN-002", 100, "Ad Jc", "Jh Ts 6s 9s", "25 c/x 32 c/x"),
    Spot("TN-003", "M", "Ac 5c|Ac 4c", "Ks 8c 2h Qc", "25 c/x 18~ c/x"),
    Spot("TN-004", 100, "9s 9d|Th Td", "7h 4d 2c Ah", "30 c/x 25~ c/x"),
    Spot("TN-005", "R", "Ac Kh|Qc Qh", "Ks 8h 4s 2d", "25 80 c/55~ c/"),

    Spot("TN-006", 15, "Ah 4h", "Kh 7h 2c 9h", "30 c/x 35 c/x !"),
    Spot("TN-007", "S", "8d 7c|8s 7d", "9h 6s 3c 5h", "20 c/x 15~ c/40~"),
    Spot("TN-008", "R", "Kd Qd|Jd Td", "Ad 8d 7c 7d", "30 c/x 35~ c/x"),
    Spot("TN-009", "D", "Qh Jh|Qs Js", "Ts 8c 3d 9c", "25 c/x 23 c/x 75 241~"),
    Spot("TN-010", "M", "As Kd|Ac Qd", "Ad 6c 4c 2c", "27 c/31~ c/78~"),

    Spot("TN-011", 12, "Ac Kc", "Qc 8c 4d 2s", "25 c/x 30 c/x 56 !"),
    Spot("TN-012", "M", "9s 9c|7d 7c", "Qd 8h 3d Ks", "25 c/x 24~ c/x 85~"),
    Spot("TN-013", "D", "Qh Jd|Qd 8c", "Qs Ts 4c 6h", "30 c/x 42~ c/x 188~"),
    Spot("TN-014", 100, "Kh Js", "Kd 9c 5s 2d", "25 c/x 31 c/x 80"),
    Spot("TN-015", 100, "Kh Js", "Kd 9c 5s 2d", "25 c/x 31 c/x 80"),

    Spot("TN-016", 180, "7c 7d", "Ks 7h 3h Js", "25 c/x x/x 35 134"),
    Spot("TN-017", "R", "Ac 6d|Ah 9s", "Qc 8c 4h Ad", "22~ c/x x/x"),
    Spot("TN-018", 100, "6s 5s|8s 7s", "9s 4c 3d 2s", "25 c/x x/"),
    Spot("TN-019", "M", "Jd Td|Qd Jd", "Kc 9d 6s 8d", "25 c/x x/x 45~"),
    Spot("TN-020", 13, "8c 8s", "8d 8h 3s Kh", "25 c/x x/x 45 !"),

    Spot("TN-021", 100, "Ah As|Kd Ks", "Qc 8d 4s 3c", "30 95 c/x 72~ c/x"),
    Spot("TN-022", 225, "Ah Qh", "Qs 7c 2h Jh", "25 c/x 55 c/x"),
    Spot("TN-023", "R", "Ts 9h|Th 9s", "Jc 8s 7d 2d", "26~ c/33 c/"),
    Spot("TN-024", "M", "Kh Th|Jh 9h", "Ks Js 6h 4d", "25 72 c/52~ c/"),
    Spot("TN-025", 8, "Qs 8d", "Qc 9h 6s 7h", "20 c/x 25 c/x 23"),

    Spot("RV-001", 50, "As Ks", "Qs Js Ts 7d 2c", "30 c/x 20 c/x 50 c/!"),
    Spot("RV-002", "D", "9s 9c|7c 7d", "9d 7s 2h 2s Kc", "28 c/x 31 c/x 94~ c/x"),
    Spot("RV-003", "M", "Kh Jd|Kc Qd", "Ks 7d 3h 8s 2c", "25 c/x 26~ c/x x/x"),
    Spot("RV-004", "M", "8s 7s|8d 7d", "9c 6s Kh 5h 2d", "25 c/x x/55~ c/"),
    Spot("RV-005", 100, "Qc Qd|Js Jh", "Tc 8h 5s 3c Ad", "25 81~ c/60 c/x x/"),

    Spot("RV-006", "S", "Jc Tc|9c 8c", "Ac 7c 3d Qh 2s", "20 c/x 18~ c/x x/x"),
    Spot("RV-007", 14, "As 4d", "Ks 8s 2h 6s Jh", "25 c/x 20 c/x 35 c/x"),
    Spot("RV-008", "R", "Ts 9s|Th 9h", "Jc 8d 3c 5s 2d", "25 c/x 24 c/x 62~ c/x"),
    Spot("RV-009", "D", "Ad Jc|Ac Td", "Qh 6h 4s 4c Kh", "28 c/x x/x 40~ c/"),
    Spot("RV-010", "M", "5h 4h|6c 5c", "Kc 8s 7d 2h Qs", "25 c/x x/x x/x"),

    Spot("RV-011", 10, "4h 3s", "Ad Kc Qh Js Tc", "20 c/x x/x 30 c/x !"),
    Spot("RV-012", "M", "Ad 5d|As 3s", "Ac Td 7s Qc 9h", "25 c/x 20 c/x x/x 78~"),
    Spot("RV-013", "D", "8h 8c|7s 7d", "Jc 9c 4s 2d 2h", "25 c/x 26 c/x 81~ c/x 345~"),
    Spot("RV-014", 100, "Qc Th", "Ts 8d 6s 5h 2d", "25 c/x 25 c/x 50 c/x 50"),
    Spot("RV-015", 100, "Qc Th", "Ts 8d 6s 5h 2d", "25 c/x 25 c/x 50 c/x 150"),

    Spot("RV-016", 150, "Qh Jc", "Ts 9h 3s 8c 2d", "25 c/x 35 c/x 90 c/x 225 !"),
    Spot("RV-017", "R", "Ad Qc|As Jc", "Ah 9s 4c 8s 5s", "25 c/x 27 c/x x/x 52 172~"),
    Spot("RV-018", 100, "Kc 7s", "Kd Kh 7c 3h 2d", "30 90 c/64 c/166 c/!"),
    Spot("RV-019", "M", "8d 6c|8h 5c", "9s 7d 4d 2c 6s", "20 c/x 20 c/x 47 c/x !"),
    Spot("RV-020", 12, "Ah 2s", "Kh Jh 7h 6d 3h", "25 c/x 20 c/x x/!"),

    Spot("RV-021", 100, "Qs Js|Qd Jd", "Jc 9h 5s 3d 2c", "24~ c/x x/x 27 c/x"),
    Spot("RV-022", "S", "Ks Qh|Kh Qd", "Qc 7d 4s 9s 2h", "20 c/x 21 c/x 31~ c/x"),
    Spot("RV-023", "R", "Ad Tc|Ah 9d", "As 8d 4s 6c 3s", "25 c/x 25 c/x 62 c/x 24~"),
    Spot("RV-024", 100, "As Jd", "Jc 8h 5d 3s 2c", "25 c/x 25 c/x 50 c/x 150"),
    Spot("RV-025", 100, "As Jd", "Jc 8h 5d 3s 2c", "25 c/x 25 c/x 50 c/x 150"),
)
