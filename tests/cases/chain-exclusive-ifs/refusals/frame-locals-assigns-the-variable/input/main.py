import sys


def steps():
    state = 1
    trace = []
    if state == 1:  # |if
        trace.append(1)
        sys._getframe().f_locals["state"] = 2
    if state == 2:
        trace.append(2)
    return trace


assert steps() == [1, 2]
