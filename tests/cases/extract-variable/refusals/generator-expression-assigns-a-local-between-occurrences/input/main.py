def f(items):
    n = 1
    later = (n := item for item in items)
    first = n  # [n]
    next(later)
    return first, n


assert f([9]) == (1, 9)
