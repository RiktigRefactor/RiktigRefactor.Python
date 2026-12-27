from unittest import mock


class Order:
    def total(self):  # |total
        return 3


def make(*values):
    return Order()


with mock.patch("builtins.str", make):
    assert str("order").total() == 3
