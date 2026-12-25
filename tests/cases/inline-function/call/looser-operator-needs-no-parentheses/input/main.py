def lead(first, second):
    return first - second


def is_ahead(a, b):
    return lead(a, b) > 0  # |lead


assert is_ahead(5, 2)
assert not is_ahead(2, 5)
