import functools


class Order:
    calls = 0

    @functools.cached_property
    def total(self):  # |total
        self.calls += 1
        return self.calls


order = Order()
assert (order.total, order.total) == (1, 1)
del order.total
assert order.total == 2
order.total = 9
assert order.total == 9
