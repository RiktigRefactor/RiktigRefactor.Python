from registry import tax


RATE = 2


def total(price):
    return tax(price)
