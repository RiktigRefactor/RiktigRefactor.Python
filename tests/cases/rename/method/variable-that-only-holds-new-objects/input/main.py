class Order:
    def __init__(self, price):
        self.price = price

    def total(self):
        return self.price


order = Order(3)


def compare():
    cheap = Order(1)
    if order.total() > 2:
        cheap = Order(2)
    return cheap.total() + order.total()  # |total


assert compare() == 5
