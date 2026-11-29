import sys

x = 2  # |x


def f():
    return sys._getframe().f_globals["x"]


assert f() == 2
