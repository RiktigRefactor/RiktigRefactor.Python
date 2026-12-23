def f(items):
    n = 1
    pair = (n, items.pop())  # [items.pop()]
    later = (n := item for item in items)
    next(later)
    return pair, n


assert f([8, 9]) == ((1, 9), 8)
