import inspect


def name_of(order):  # |order
    return type(order).__name__


assert list(inspect.signature(name_of).parameters) == ["order"]
assert name_of(1) == "int"
