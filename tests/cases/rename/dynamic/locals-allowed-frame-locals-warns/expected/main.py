import sys


def f():
    y = 2
    seen = len(sys._getframe().f_locals)
    return y + seen


assert f() == 3
