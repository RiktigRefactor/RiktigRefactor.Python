class Order:
    def total(self):  # |total
        return 3


class Bill:
    def total(self):
        return 4


priced = Order()
if priced:
    priced = Bill()
assert priced.total() == 4
