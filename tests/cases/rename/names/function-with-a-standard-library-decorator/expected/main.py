import functools


@functools.cache
def total():
    return 3


assert total() == 3
