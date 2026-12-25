import shop
from shop import Order

total = 10
order = shop.Order()
assert order.amount() + Order().amount() + total == 16
assert shop.open_order.amount() == 3
