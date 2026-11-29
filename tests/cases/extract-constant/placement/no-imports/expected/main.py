# Sizes.
KNOWN_SIZES = ("small", "large")


def is_known(size):
    return size in KNOWN_SIZES


assert is_known("small")
