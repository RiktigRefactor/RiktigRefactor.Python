import inspect


def quote(price, qty):  # |quote
    return price * qty


assert quote(2, 3) == 6
[function] = [value for value in list(globals().values()) if inspect.isfunction(value)]
assert function(4, 5) == 20
