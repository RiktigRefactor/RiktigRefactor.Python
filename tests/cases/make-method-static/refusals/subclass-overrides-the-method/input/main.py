class Order:
    def __init__(self, price):
        self.price = price

    def total(self, qty):  # |total
        return self.price * qty

    def double(self):
        return self.total(2)


class Discounted(Order):
    def total(self, qty):
        return 0


assert Order(5).double() == 10
assert Discounted(5).double() == 0
