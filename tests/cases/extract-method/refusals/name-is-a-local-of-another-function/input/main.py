def price(amount):
    return amount * 2 + 1  # [amount * 2]


def other(value):
    doubled = value + value
    return doubled


assert price(4) == 9
assert other(1) == 2
