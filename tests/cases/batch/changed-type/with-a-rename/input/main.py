class Order:
    price = 3


def total(order: object):
    return order.price


assert total(Order()) == 3
