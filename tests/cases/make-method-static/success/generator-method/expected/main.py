class Order:
    def __init__(self, price):
        self.price = price

    @staticmethod
    def prices(order, qty):
        for _ in range(qty):
            yield order.price

    def total(self):
        return sum(Order.prices(self, 3))


assert Order(5).total() == 15
