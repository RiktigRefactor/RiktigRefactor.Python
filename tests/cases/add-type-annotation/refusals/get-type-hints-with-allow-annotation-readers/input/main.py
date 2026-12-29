import typing


def double(number):  # |number
    return number * 2


assert typing.get_type_hints(double) == {}
assert double(2) == 4
