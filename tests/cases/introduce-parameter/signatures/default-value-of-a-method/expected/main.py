class Order:
    def __init__(self, price):
        self.price = price

    def total(self, count, tax=5):
        return self.price * count + tax


order = Order(2)
assert [order.total(1), order.total(count=2)] == [7, 9]
