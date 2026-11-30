from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from decimal import Decimal  # |Decimal
    from fractions import Fraction


def half(value: "Fraction") -> float:
    return value / 2


assert half(4) == 2
