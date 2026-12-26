RATE = 3


def total(price):
    return price * RATE  # [RATE]


def bill(price):
    RATE = 5
    return total(price) + RATE


assert bill(1) == 8
