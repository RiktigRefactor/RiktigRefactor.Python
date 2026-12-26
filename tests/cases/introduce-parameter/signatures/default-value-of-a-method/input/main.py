class Order:
    def __init__(self, price):
        self.price = price

    def total(self, count):
        return self.price * count + 5  # [5]


order = Order(2)
assert [order.total(1), order.total(count=2)] == [7, 9]
