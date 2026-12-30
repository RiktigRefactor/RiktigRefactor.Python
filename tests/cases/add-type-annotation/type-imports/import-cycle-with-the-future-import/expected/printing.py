from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from shop import Order, Line


def lines_of(order: Order) -> list[Line]:
    return order.lines
