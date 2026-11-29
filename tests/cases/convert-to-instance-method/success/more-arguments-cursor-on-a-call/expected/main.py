class Order:
    def __init__(self, price):
        self.price = price

    def receipt(self):
        lines = [self.total(n) for n in (1, 2)]
        later = lambda: self.total(
            3,
            discount=1,
        )
        return lines, later()

    def total(order, quantity, *, discount=0):
        return order.price * quantity - discount


assert Order(5).receipt() == ([5, 10], 14)
