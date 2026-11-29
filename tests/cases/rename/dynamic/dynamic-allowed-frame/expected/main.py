import sys


def f():
    y = 2
    return y + len(sys._getframe().f_locals) * 0


assert f() == 2
