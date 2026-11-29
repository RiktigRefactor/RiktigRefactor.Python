def total(order, quantity, *, discount=0):
    return order.price * quantity - discount


class Order:
    def __init__(self, price):
        self.price = price

    def receipt(self):
        lines = [total(self, n) for n in (1, 2)]  # |total
        later = lambda: total(
            self,
            3,
            discount=1,
        )
        return lines, later()


assert Order(5).receipt() == ([5, 10], 14)
