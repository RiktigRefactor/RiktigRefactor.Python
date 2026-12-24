import pricing
import shop
from pricing import total

shop.TAX = 5
assert shop.tax() == 5
assert pricing.RATE == 3
assert total([1, 2]) == 3
