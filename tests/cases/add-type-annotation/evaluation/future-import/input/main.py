from __future__ import annotations


def make():  # |make
    return Order()


class Order:
    pass


assert isinstance(make(), Order)
