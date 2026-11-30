def total(price, tax):
    return price + tax


def bill(p, t):
    return total(p, t) * 2  # |total


assert bill(1, 2) == 6
