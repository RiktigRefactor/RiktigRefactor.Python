def total(price, count, tax):
    return price * count * tax


def bill(price):
    return total(price, 2, 1.25) + total(price, count=4, tax=1.25)


assert bill(8) == 60
