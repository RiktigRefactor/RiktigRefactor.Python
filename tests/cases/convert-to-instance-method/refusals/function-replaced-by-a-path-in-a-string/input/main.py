from unittest import mock


def total(order, quantity):  # |total
    return order.price * quantity


class Order:
    def __init__(self, price):
        self.price = price

    def receipt(self):
        return total(self, 2)


with mock.patch("main.total", lambda order, quantity: "patched"):
    import main

    assert main.Order(5).receipt() == "patched"
