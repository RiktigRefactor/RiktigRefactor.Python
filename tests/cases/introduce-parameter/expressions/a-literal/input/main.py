def total(price, count):
    return price * count * 1.25  # [1.25]


def bill(price):
    return total(price, 2) + total(price, count=4)


assert bill(8) == 60
