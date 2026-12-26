class Order:
    total = 0

    def __str__(self):
        self.total += 1
        return "order"


def update(order):
    before = order.total  # [order.total]
    print(order)
    return before, order.total


assert update(Order()) == (0, 1)
