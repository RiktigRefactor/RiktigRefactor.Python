class Order:
    def __init__(self, price):
        self.price = price

    def total(self, qty):
        return self.price * qty

    def double(self):
        return self.total(2)  # |total


assert Order(5).double() == 10
