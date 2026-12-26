class Order:
    price = 2


def total(order):
    first = order.price  # [order.price]
    second = order.price
    order.price = 0
    return first + second


assert total(Order()) == 4
