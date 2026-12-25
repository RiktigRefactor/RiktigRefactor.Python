class Order:
    price = 2


def total(order):
    unit = order.price
    first = unit
    second = unit
    order.price = 0
    return first + second


assert total(Order()) == 4
