import functools


@functools.cache
def square(n):  # |n
    return n * n


m = 3
assert square(m) == 9
