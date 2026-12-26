RATE = 3


def total(price):
    return price * RATE


def bill(price):
    return total(price)


assert bill(2) == 6
