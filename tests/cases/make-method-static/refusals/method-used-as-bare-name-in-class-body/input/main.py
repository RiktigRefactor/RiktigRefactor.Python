class Order:
    def __init__(self, price):
        self.price = price

    def total(self, qty):  # |total
        return self.price * qty

    alias = total

    def double(self):
        return self.alias(2)


assert Order(5).double() == 10
