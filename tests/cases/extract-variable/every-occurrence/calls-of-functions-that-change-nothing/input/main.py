import logging

log = logging.getLogger("orders")


class Order:
    def __init__(self, total):
        self.total = total


def names_of(order):
    names = []
    names.append(str(order.total))
    return names


def update(order, tell):
    before = order.total  # [order.total]
    log.info("before %s", names_of(order))
    copy = Order(before)
    copy.total = 7
    tell(order.total)


seen = []
update(Order(5), seen.append)
assert seen == [5]
