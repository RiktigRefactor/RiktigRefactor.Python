import functools


class Order:
    @functools.cached_property
    def total(self):  # |total
        return 3


order = Order()
assert order.total == 3
assert list(order.__dict__) == ["to" + "tal"]
