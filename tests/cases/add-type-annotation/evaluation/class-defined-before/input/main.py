class Order:
    pass


def copy(order):  # |copy
    return Order()


assert isinstance(copy(Order()), Order)
