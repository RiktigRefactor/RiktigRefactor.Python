import typing


def make():  # |make
    return Order()


READ_EARLY = typing.get_type_hints(make)


class Order:
    pass


assert READ_EARLY == {}
assert isinstance(make(), Order)
