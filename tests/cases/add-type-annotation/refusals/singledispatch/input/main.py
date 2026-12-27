import functools


@functools.singledispatch
def show(value):
    return "?"


@show.register(int)
def show_number(value):  # |value
    return "number"


@functools.singledispatch
def size(value):
    return 0


def of_text(value):
    return len(value)


size.register(str, of_text)
assert show(1) == "number"
assert size("ab") == 2
