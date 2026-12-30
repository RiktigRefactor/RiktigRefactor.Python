import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from shop import Order


def name_of(order: "Order"):
    return type(order).__name__


assert name_of(1) == "int"
assert "shop" not in sys.modules
