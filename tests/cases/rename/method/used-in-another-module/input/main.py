import shop
from shop import Order

total = 10
order = shop.Order()
assert order.total() + Order().total() + total == 16
assert shop.open_order.total() == 3
