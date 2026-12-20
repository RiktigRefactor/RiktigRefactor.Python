import os

__path__ = [os.path.join(os.path.dirname(__file__), "extensions")]


def price(amount):
    return amount * 2 + 1  # [amount * 2]
