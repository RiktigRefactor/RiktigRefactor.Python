from orders import Order, describe

assert Order().text() == "order 1"
assert describe(None, 2) == "order 2"
