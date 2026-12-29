def total(order: object):  # |order
    return order.price


class Order:
    price = 3


assert total(Order()) == 3
