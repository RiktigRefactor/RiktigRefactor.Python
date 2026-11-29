import sys


def f():
    x = 2  # |x
    return x + len(sys._getframe().f_locals) * 0


assert f() == 2
