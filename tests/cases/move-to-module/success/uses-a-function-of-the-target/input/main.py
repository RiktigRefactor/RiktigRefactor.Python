from pricing import rate


def total(price):  # |total
    return price * rate()


assert total(2) == 4
