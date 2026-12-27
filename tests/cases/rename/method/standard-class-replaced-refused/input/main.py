import datetime


class Order:
    def total(self):  # |total
        return 3


def make(*values):
    return Order()


datetime.date = make
today = datetime.date(2026, 12, 26)
assert today.total() == 3
