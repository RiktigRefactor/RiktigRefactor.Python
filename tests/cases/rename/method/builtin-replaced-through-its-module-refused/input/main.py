import builtins


class Order:
    def total(self):  # |total
        return 3


def make(*values):
    return Order()


builtins.str = make
name = str("order")
assert name.total() == 3
