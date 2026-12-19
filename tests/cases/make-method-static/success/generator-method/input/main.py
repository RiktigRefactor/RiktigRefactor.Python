class Order:
    def __init__(self, price):
        self.price = price

    def prices(self, qty):  # |prices
        for _ in range(qty):
            yield self.price

    def total(self):
        return sum(self.prices(3))


assert Order(5).total() == 15
