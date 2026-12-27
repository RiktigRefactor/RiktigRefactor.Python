import typing


def convert(function, text):
    hints = typing.get_type_hints(function)
    return function(hints.get("number", str)(text))


def double(number):  # |number
    return number * 2


assert convert(double, "2") == "22"
