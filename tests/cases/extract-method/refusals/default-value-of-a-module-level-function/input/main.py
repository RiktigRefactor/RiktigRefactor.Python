BASE = 2


def price(amount, rate=BASE * 3):  # [BASE * 3]
    return amount * rate


assert price(2) == 12
