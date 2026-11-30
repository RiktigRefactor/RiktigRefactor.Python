import pricing
from fractions import Fraction as Ratio


from pricing import half


assert half(3) == Ratio(3, 2)
assert pricing.rounded(2.5) == 2
