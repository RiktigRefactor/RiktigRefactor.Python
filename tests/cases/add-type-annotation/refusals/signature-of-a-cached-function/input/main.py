import functools
import inspect


@functools.cache
def total(count):  # |count
    return count


assert str(inspect.signature(total)) == "(count)"
