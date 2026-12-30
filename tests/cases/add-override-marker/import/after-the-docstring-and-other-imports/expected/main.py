"""Prices."""

from __future__ import annotations

import math
from decimal import Decimal  # exact
from typing import override

RATE = Decimal(1)


class Rounded(Exception):
    @override
    def __str__(self):
        return str(math.floor(2.5))


assert (__doc__, str(Rounded()), RATE) == ("Prices.", "2", 1)
