import typing


def double(price: float):  # |price
    return price * 2


assert typing.get_type_hints(double) == {"price": float}
