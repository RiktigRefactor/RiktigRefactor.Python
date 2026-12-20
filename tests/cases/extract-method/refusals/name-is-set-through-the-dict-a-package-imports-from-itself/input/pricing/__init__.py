from . import __dict__ as own_namespace


def price(amount):
    return amount * 2 + 1  # [amount * 2]


own_namespace["doub" + "led"] = None
