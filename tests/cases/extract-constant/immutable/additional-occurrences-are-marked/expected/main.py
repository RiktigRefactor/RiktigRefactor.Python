VAT = 2


def taxes(price, shipping):
    return price * VAT + VAT * shipping


def tax(price):
    return price * VAT


assert taxes(1, 2) == 6
assert tax(4) == 8
