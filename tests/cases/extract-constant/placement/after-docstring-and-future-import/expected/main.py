"""Scores, with a floor."""

from __future__ import annotations

import math

MINIMUM = -10


def floor_or_minimum(value):
    return max(math.floor(value), MINIMUM)


assert floor_or_minimum(-20.5) == -10
assert floor_or_minimum(3.5) == 3
assert __doc__ == "Scores, with a floor."
