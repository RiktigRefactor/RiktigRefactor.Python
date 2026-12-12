import helpers


def price(amount):
    return amount * 2 + 1  # [amount * 2]


assert price(4) == 9
assert not helpers.main_has("doubled")
