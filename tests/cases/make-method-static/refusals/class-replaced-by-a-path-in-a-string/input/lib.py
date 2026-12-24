class Order:
    def __init__(self, price):
        self.price = price

    def total(self, quantity):  # |total
        return self.price * quantity

    def double(self):
        return self.total(2)


def make():
    return Order(5)
