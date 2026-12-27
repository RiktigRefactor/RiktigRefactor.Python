def make() -> "Order":
    return Order()


class Order:
    pass


assert isinstance(make(), Order)
