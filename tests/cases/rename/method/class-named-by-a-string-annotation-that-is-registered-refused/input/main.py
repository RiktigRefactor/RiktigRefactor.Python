import functools


class Order:
    def total(self):  # |total
        return 3

    def label(self):
        return self.total()


@functools.singledispatch
def show(order):
    pass


@show.register
def show_order(order: "Order"):
    pass


Kind = list(show.registry)[1]

class Special(Kind):
    def total(self):
        return 5


assert Special().label() == 5
