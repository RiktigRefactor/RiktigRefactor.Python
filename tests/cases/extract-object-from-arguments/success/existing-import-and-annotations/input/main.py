from dataclasses import dataclass


@dataclass
class Other:
    x: int


def _quote(price: int, qty: int):  # |_quote
    return [price * qty for _ in range(qty)]


assert _quote(2, 2) == [4, 4]
