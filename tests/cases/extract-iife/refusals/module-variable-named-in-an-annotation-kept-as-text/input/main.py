from __future__ import annotations

import typing


def total(items: typing.List[Decimal]) -> Decimal:
    return sum(items)


# [
from decimal import Decimal
hints = typing.get_type_hints(total)
# ]
assert hints["return"] is Decimal
