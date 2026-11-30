def total(price, tax):
    return price + tax


def bill(p, t):
    price = p
    tax = t
    return (price + tax) * 2


assert bill(1, 2) == 6
