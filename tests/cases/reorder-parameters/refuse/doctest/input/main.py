import doctest


def subtract(a, b):  # |subtract
    """
    >>> subtract(5, 3)
    2
    """
    return a - b


assert doctest.testmod().failed == 0
