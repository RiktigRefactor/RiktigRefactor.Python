import functools


@functools.cache
def amount():  # |amount
    return 3


assert amount() == 3
