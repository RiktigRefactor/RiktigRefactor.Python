import pricing
import shop
from pricing import total
from shop.orders import DIFFERENCES

assert DIFFERENCES == [8, 7]
assert (total(3, 9), pricing.total(4, 9), shop.compute(5, 9)) == (6, 5, 4)
