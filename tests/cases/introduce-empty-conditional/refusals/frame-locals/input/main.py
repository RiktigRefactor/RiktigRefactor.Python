import sys


def change():
    sys._getframe(1).f_locals["x"] = 3


def f(x):
    change()
    return 1  # |return


assert f(1) == 1
