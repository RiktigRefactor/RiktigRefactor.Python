from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from shop import Line
    from shop import Order
else:
    Line = None


def first(orders: "dict[str, Order]", line: "Line" = None):
    return next(iter(orders))


assert first({"a": 1}) == "a"
assert Line is None
