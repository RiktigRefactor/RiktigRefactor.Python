import inspect


def total(price: int, tax):
    return price + tax


assert list(inspect.signature(total).parameters) == ["price", "tax"]
assert total(1, 2) == 3
