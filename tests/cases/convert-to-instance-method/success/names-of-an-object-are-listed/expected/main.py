class Order:
    def __init__(self, price):
        self.price = price

    def doubled(self):
        return self.total() * 2

    def total(order):
        return order.price


assert Order(4).doubled() == 8
assert "price" in dir(Order(4))
