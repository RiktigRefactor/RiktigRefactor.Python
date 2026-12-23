def f(items):
    n = 1  # |n
    first = n + 1
    n = 2
    later = (n := item for item in items)
    next(later)
    return first, n


assert f([9]) == (2, 9)
