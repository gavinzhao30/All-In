"""Per-run spending controls. All arithmetic is in decimal US dollars."""

from dataclasses import dataclass
from decimal import Decimal


def dollars(value: str) -> Decimal:
    if not isinstance(value, str):
        raise ValueError("Specify USD amounts as decimal strings.")
    try:
        amount = Decimal(value)
    except ArithmeticError as exc:
        raise ValueError("Invalid USD amount.") from exc
    if not amount.is_finite() or amount < 0:
        raise ValueError("USD amounts must be finite and nonnegative.")
    return amount


@dataclass(frozen=True)
class Usage:
    input_tokens: int
    output_tokens: int
    cached_tokens: int = 0
    reasoning_tokens: int = 0

    def __post_init__(self):
        if any(type(n) is not int or n < 0 for n in vars(self).values()):
            raise ValueError("Invalid token counts.")
        if self.cached_tokens > self.input_tokens or self.reasoning_tokens > self.output_tokens:
            raise ValueError("Invalid token breakdown.")


class Budget:
    def __init__(self, settings):
        # Only an explicit opt-in disables the dollar cap. Zero still blocks.
        limit = settings.spending_limit_usd
        self.limit = None if limit == "uncapped" else dollars(limit)
        self.input = dollars(settings.input_per_million_usd)
        self.cached = dollars(settings.cached_per_million_usd)
        self.output = dollars(settings.output_per_million_usd)
        if not self.input or not self.output or self.cached > self.input:
            raise ValueError("Check model rates before running.")
        self.spent = Decimal(0)
        self.reserved = Decimal(0)

    def cost(self, usage: Usage) -> Decimal:
        # Reasoning tokens already count towards the output total.
        return ((usage.input_tokens - usage.cached_tokens) * self.input
                + usage.cached_tokens * self.cached
                + usage.output_tokens * self.output) / 1_000_000

    def fits(self, maximum: Decimal) -> bool:
        return self.limit is None or self.spent + self.reserved + maximum <= self.limit

    def settle(self, maximum: Decimal, cost: Decimal | None):
        # No reliable usage after an interrupted request. Keep its reservation.
        if cost is not None:
            self.reserved -= maximum
            self.spent += cost
