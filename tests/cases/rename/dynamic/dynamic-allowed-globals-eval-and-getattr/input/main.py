import sys

x = 2  # |x


def f():
    other = getattr(sys, "x", 0)
    return x + eval("0") + len(globals()) * 0 + other


assert f() == 2
