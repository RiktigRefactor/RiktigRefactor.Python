class Order:
    def __init__(self, price):
        self.price = price

    def total(self, qty):  # |total
        return self.price * qty

    def double(self):
        Order = "shadow"
        return self.total(2) if Order else 0


assert Order(5).double() == 10
