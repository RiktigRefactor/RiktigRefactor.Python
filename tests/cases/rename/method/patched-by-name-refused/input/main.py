from unittest import mock


class Order:
    def total(self):  # |total
        return 3


order = Order()
with mock.patch.object(order, "total", return_value=5):
    assert order.total() == 5
