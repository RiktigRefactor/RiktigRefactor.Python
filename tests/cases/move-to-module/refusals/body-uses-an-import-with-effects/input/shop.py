import pricing
from registry import tax


def total(price):  # |total
    return tax(price)


assert total(1) == 1
