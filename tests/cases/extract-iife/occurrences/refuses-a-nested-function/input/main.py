def later(a, b):
    first = a + b  # [a + b]
    return first, lambda: a + b


first, read = later(1, 2)
assert (first, read()) == (3, 3)
