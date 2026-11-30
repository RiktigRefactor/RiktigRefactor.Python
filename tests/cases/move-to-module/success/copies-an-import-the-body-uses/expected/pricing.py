"""Prices."""

import math
from fractions import Fraction as Ratio


def rounded(price):
    return math.floor(price)


def half(price):
    return Ratio(price, 2)
