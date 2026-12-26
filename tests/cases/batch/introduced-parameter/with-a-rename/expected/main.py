FACTOR = 3


def price_of(price, rate):
    return price * rate


def bill(price):
    return price_of(price, FACTOR)


assert bill(2) == 6
