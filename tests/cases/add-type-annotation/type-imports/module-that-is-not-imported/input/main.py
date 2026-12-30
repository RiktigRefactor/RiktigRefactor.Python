import sys


def name_of(order):  # |order
    return type(order).__name__


assert name_of(1) == "int"
assert "shop" not in sys.modules
