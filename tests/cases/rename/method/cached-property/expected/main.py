import functools


class Order:
    calls = 0

    @functools.cached_property
    def amount(self):
        self.calls += 1
        return self.calls


order = Order()
assert (order.amount, order.amount) == (1, 1)
del order.amount
assert order.amount == 2
order.amount = 9
assert order.amount == 9
