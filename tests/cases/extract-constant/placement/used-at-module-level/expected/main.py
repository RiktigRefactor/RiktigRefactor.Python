import sys

KNOWN_SIZES = ("small", "large")


def is_known(size):
    return size in KNOWN_SIZES


known = KNOWN_SIZES
assert known == ("small", "large")
assert is_known("small")
assert not is_known("medium")
assert sys.version_info >= (3, 13)
