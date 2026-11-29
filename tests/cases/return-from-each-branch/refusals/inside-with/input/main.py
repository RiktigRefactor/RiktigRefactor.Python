import contextlib


def choose(condition):
    with contextlib.nullcontext():
        if condition:
            choice = "yes"
        else:
            choice = "no"
        return choice  # |choice


assert choose(True) == "yes"
assert choose(False) == "no"
