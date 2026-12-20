class Order:
    def __init__(self, price):
        self.price = price

    def total(self, qty):  # |total
        return self.price * qty


class Quote:
    price = 5

    def total(self, qty):
        return self.price * qty * 10


assert Order(5).total(2) == 10
assert Quote().total(2) == 100
