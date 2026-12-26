def later(size):
    first = size  # [size]
    return first, lambda: size


first, read = later(3)
assert (first, read()) == (3, 3)
