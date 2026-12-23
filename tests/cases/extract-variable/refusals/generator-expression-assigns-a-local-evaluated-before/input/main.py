def f(items):
    n = 1
    later = (n := item for item in items)
    return n, next(later)  # [next(later)]


assert f([9]) == (1, 9)
