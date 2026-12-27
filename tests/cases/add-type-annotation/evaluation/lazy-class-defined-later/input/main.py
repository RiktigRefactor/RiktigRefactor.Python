def make():  # |make
    return Order()


class Order:
    pass


assert isinstance(make(), Order)
