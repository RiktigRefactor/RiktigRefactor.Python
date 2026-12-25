class Order:
    def __init__(self, price):
        self.price = price

    def amount(self):
        return self.price


order = Order(3)


def compare():
    cheap = Order(1)
    if order.amount() > 2:
        cheap = Order(2)
    return cheap.amount() + order.amount()


assert compare() == 5
