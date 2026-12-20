# Sizes.
KNOWN_SIZES = ("small", "large")


def is_known(size):
    return size in KNOWN_SIZES


assert is_known("small")
assert is_known("large")
assert not is_known("medium")
