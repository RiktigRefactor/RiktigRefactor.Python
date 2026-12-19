def price(amount):
    return amount * 2 + 1  # [amount * 2]


def plugin():
    return globals().get("doubled")


assert price(4) == 9
assert plugin() is None
