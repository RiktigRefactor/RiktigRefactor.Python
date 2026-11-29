import sys

y = 2


def f():
    other = getattr(sys, "x", 0)
    return y + eval("0") + len(globals()) * 0 + other


assert f() == 2
