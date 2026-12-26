class Order:
    def __init__(self, total):
        self.total = total


def clear(order):
    order.total = 0


def finish(order):
    clear(order)


def update(order):
    before = order.total  # [order.total]
    finish(order)
    return before, order.total


assert update(Order(5)) == (5, 0)
