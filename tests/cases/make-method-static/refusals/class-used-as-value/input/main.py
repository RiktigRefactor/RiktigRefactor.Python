class Order:
    def __init__(self, price):
        self.price = price

    def total(self, qty):  # |total
        return self.price * qty

    def double(self):
        return self.total(2)


Discounted = type("Discounted", (Order,), {"total": lambda self, qty: 0})
assert Order(5).double() == 10
assert Discounted(5).double() == 0
