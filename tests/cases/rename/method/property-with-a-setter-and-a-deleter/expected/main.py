class Order:
    def __init__(self):
        self.amount = 1

    @property
    def amount(self):
        return self.value

    @amount.setter
    def amount(self, value):
        self.value = value

    @amount.deleter
    def amount(self):
        self.value = 0

    def double(self):
        self.amount *= 2


class Invoice:
    def __init__(self):
        self.total = 7


order = Order()
order.double()
order.amount += 3
assert order.amount == 5
del order.amount
assert order.amount == 0
assert Invoice().total == 7
