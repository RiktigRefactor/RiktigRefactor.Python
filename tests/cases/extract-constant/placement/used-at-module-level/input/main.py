import sys


def is_known(size):
    return size in ("small", "large")


known = ("small", "large")  # [("small", "large")]
assert known == ("small", "large")
assert is_known("small")
assert not is_known("medium")
assert sys.version_info >= (3, 13)
