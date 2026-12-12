def price(amount):
    return amount * 2 + 1  # [amount * 2]


def __getattr__(name):
    return lambda value: f"computed {value}"
