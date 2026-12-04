"""
>>> describe()
'original'
"""
import doctest


def describe():  # |describe
    return "original"


assert doctest.testmod().failed == 0
