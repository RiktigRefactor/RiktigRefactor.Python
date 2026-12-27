class Order:
    pass


def copy(order: Order) -> Order:
    return Order()


assert isinstance(copy(Order()), Order)
