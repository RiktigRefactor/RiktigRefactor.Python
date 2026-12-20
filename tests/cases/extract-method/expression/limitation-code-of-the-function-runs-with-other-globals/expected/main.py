import types


def doubled(amount):
    return amount * 2

def price(amount):
    return doubled(amount) + 1


def with_other_globals(function):
    # A limitation: after the extraction, calling this copy fails, since its globals have no new function.
    return types.FunctionType(function.__code__, {})


assert price(4) == 9
assert with_other_globals(price).__name__ == "price"
