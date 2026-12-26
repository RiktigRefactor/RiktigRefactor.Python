rate = 1


def total(price):
    global rate
    first = price * rate  # [price * rate]
    rate = 3
    return first + price * rate


assert total(2) == 8
