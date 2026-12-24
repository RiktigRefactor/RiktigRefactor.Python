import functools


def subtract(a, b):  # |subtract
    return a - b


assert functools.partial(subtract, 5)(3) == 2
