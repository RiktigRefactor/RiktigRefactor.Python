LETTERS = {1: "x", 2: "y"}


def a(key):
    return LETTERS[key]


def b(key):
    return LETTERS[key]


assert a(1) == b(1) == "x"
