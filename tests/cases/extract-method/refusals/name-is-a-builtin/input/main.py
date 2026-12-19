def size(items):
    return len(items) * 2  # [len(items) * 2]


def count(items):
    return len(items)


assert size([1, 2]) == 4
assert count([1, 2, 3]) == 3
