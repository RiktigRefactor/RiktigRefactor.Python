class Order:
    def __init__(self, price):
        self.price = price

    @staticmethod
    def total(order, qty, extra=0):
        return order.price * qty + extra

    def keyword(self):
        return Order.total(self, 3, extra=1)

    def multi_line(self):
        return Order.total(self,
            qty=2,
            extra=1,
        )


assert Order(5).keyword() == 16
assert Order(5).multi_line() == 11
