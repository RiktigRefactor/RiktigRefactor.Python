from typing import Callable, Dict, List, Optional, Tuple


class Price:
    def __init__(self, amount):
        self.amount = amount


def total(
    price: Price,
    discounts: Dict[str, Tuple[int, ...]] = {},
    rounded: Callable[[int], int] = round,
    qty: Optional[List[int]] = None,
) -> int:
    return rounded(price.amount * sum(qty or [1]) - len(discounts))


assert total(Price(5), qty=[2, 3]) == 25
assert total(Price(5), qty=[2], discounts={"a": (1, 2)}) == 9
