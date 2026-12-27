class Order:
    def __init__(self):
        self.total = 1

    @property
    def total(self):  # |total
        return self.value

    @total.setter
    def total(self, value):
        self.value = value

    @total.deleter
    def total(self):
        self.value = 0

    def double(self):
        self.total *= 2


class Invoice:
    def __init__(self):
        self.total = 7


order = Order()
order.double()
order.total += 3
assert order.total == 5
del order.total
assert order.total == 0
assert Invoice().total == 7
