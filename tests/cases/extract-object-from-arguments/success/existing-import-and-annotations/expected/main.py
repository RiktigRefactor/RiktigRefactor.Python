from dataclasses import dataclass


@dataclass
class Other:
    x: int


@dataclass(frozen=True)
class QuoteLine:
    price: int
    qty: int


def _quote(line: QuoteLine):
    return [line.price * line.qty for _ in range(line.qty)]


assert _quote(QuoteLine(2, 2)) == [4, 4]
