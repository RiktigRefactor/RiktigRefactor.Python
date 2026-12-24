def total(order):  # |total
    return order.price


class Order:
    def __init__(self, price):
        self.price = price

    def doubled(self):
        return total(self) * 2


assert Order(4).doubled() == 8
assert "price" in dir(Order(4))
