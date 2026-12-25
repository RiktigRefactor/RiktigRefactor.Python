def lead(first, second):
    return first - second


def is_ahead(a, b):
    first = a
    second = b
    return first - second > 0


assert is_ahead(5, 2)
assert not is_ahead(2, 5)
