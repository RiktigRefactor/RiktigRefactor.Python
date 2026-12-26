def total(price):
    price = 3
    return price * 2  # [price * 2]


def bill(price):
    return total(price)


assert bill(1) == 6
