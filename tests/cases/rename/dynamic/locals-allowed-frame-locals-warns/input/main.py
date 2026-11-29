import sys


def f():
    x = 2  # |x
    seen = len(sys._getframe().f_locals)
    return x + seen


assert f() == 3
