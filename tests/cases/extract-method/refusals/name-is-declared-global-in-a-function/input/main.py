def price(amount):
    return amount * 2 + 1  # [amount * 2]


def reset():
    global doubled
    doubled = None


assert price(4) == 9
reset()
assert price(4) == 9
