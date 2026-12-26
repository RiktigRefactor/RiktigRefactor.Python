import typing
from typing import Annotated


def total(order):  # |total
    return order.price


class Order:
    def __init__(self):
        self.price = 3

    def show(self):
        return total(self)


def run(value: "Annotated[int, total]" = 1):
    return value


metadata = typing.get_type_hints(run, include_extras=True)["value"].__metadata__
assert metadata[0](Order()) == 3 and Order().show() == 3
