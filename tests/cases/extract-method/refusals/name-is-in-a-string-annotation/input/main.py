import typing


def price(amount: "Amount"):
    return amount * 2 + 1  # [amount * 2]


try:
    typing.get_type_hints(price)
except NameError:
    resolved = False
else:
    resolved = True

assert price(4) == 9
assert not resolved
