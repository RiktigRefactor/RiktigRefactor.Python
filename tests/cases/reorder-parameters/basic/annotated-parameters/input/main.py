from typing import Callable, Dict, List, Optional, Tuple


class Price:
    def __init__(self, amount):
        self.amount = amount


def total(  # |total
    price: Price,
    qty: Optional[List[int]] = None,
    discounts: Dict[str, Tuple[int, ...]] = {},
    rounded: Callable[[int], int] = round,
) -> int:
    return rounded(price.amount * sum(qty or [1]) - len(discounts))


assert total(Price(5), [2, 3]) == 25
assert total(Price(5), [2], {"a": (1, 2)}) == 9
