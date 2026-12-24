import pricing
import shop
from pricing import total
from shop.orders import DIFFERENCES

assert DIFFERENCES == [8, 7]
assert (total(9, 3), pricing.total(9, 4), shop.compute(9, 5)) == (6, 5, 4)
