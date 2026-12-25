import typing

import shop


def name():
    return "Order"


Kind = typing.get_args(typing.Optional[name()])[0].evaluate(owner=shop.anchor)

class Special(Kind):
    def total(self):
        return 5


assert Special().label() == 5
