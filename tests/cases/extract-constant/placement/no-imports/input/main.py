# Sizes.
def is_known(size):
    return size in ("small", "large")  # [("small", "large")]


assert is_known("small")
assert is_known("large")
assert not is_known("medium")
