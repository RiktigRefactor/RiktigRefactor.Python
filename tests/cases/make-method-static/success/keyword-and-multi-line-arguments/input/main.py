class Order:
    def __init__(self, price):
        self.price = price

    def total(self, qty, extra=0):  # |total
        return self.price * qty + extra

    def keyword(self):
        return self.total(3, extra=1)

    def multi_line(self):
        return self.total(
            qty=2,
            extra=1,
        )


assert Order(5).keyword() == 16
assert Order(5).multi_line() == 11
