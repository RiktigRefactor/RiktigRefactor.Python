import sys


def names_of_caller():
    return list(sys._getframe(1).f_locals)


def names(a, b):  # |names
    return names_of_caller()


assert names(1, 2) == ["a", "b"]
