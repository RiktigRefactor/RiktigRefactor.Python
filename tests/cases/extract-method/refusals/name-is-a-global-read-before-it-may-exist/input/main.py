def price(amount):
    return amount * 2 + 1  # [amount * 2]


def has_plugin():
    try:
        doubled
    except NameError:
        return False
    return True


assert price(4) == 9
assert not has_plugin()
