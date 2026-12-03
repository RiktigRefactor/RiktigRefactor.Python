class Order:
    def __init__(self, price):
        self.price = price

    def total(self, qty):  # |total
        return self.price * qty

    def double(self):
        return self.total(2)


assert getattr(Order(5), "total")(2) == 10
