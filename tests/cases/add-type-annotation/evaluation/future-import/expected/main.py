from __future__ import annotations


def make() -> Order:
    return Order()


class Order:
    pass


assert isinstance(make(), Order)
