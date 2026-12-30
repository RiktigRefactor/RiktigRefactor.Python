from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from shop import Line
else:
    Line = None


def first(orders: dict, line: "Line" = None):  # |orders
    return next(iter(orders))


assert first({"a": 1}) == "a"
assert Line is None
