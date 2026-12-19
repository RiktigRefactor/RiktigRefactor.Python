import shop
from order import Order

print(Order.RATE, shop.describe())
assert shop.describe() == "fixed"
