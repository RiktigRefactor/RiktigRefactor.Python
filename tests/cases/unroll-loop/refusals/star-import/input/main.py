from helpers import *


def collect():
    out = []
    for value in range(2):  # |for
        out.append(value)
    return out


assert collect() == ["from helpers"]
