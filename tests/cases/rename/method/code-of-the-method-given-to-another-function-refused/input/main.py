class Order:
    def total(self):  # |total
        return 3

    def label(self):
        return self.total()


class Stub:
    def total(self):
        return 5


def show(self):
    pass


show.__code__ = Order().label.__code__
assert show(Stub()) == 5
