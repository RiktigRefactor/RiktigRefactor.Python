order = 2


class Order:
    def __init__(self, price):
        self.price = price

    def total(self, qty):  # |total
        return self.price * qty * order

    def double(self):
        return self.total(1)


assert Order(5).double() == 10
