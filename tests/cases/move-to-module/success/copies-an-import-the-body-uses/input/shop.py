import pricing
from fractions import Fraction as Ratio


def half(price):  # |half
    return Ratio(price, 2)


assert half(3) == Ratio(3, 2)
assert pricing.rounded(2.5) == 2
