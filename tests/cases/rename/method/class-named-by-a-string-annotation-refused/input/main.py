import typing


class Order:
    def total(self):  # |total
        return 3

    def label(self):
        return self.total()


def show(order: "Order"):
    pass


Kind = typing.get_type_hints(show)["order"]

class Special(Kind):
    def total(self):
        return 5


assert Special().label() == 5
