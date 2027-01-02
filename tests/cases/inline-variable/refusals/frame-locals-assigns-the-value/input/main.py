import sys


def change():
    sys._getframe(1).f_locals["price"] = 2


def first_price(price):
    value = price  # |value
    change()
    return value


assert first_price(1) == 1
