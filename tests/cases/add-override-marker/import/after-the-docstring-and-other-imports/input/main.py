"""Prices."""

from __future__ import annotations

import math
from decimal import Decimal  # exact

RATE = Decimal(1)


class Rounded(Exception):
    def __str__(self):  # |__str__
        return str(math.floor(2.5))


assert (__doc__, str(Rounded()), RATE) == ("Prices.", "2", 1)
