from __future__ import annotations


def half(price: Money[3]):  # |price
    return price / 2


assert half(3) == 1.5
