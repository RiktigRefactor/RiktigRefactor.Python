import functools


@functools.cache
def square(m):
    return m * m


m = 3
assert square(m) == 9
