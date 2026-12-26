class Order:
    price = 2


def total(order):
    first = order.price  # [order.price]
    order.price = 5
    return first + order.price


assert total(Order()) == 7
