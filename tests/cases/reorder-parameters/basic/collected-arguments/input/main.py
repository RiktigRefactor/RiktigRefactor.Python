def join(a, b, *rest, last=0, **others):  # |join
    return a, b, rest, last, list(others.items())


assert join(1, 2) == (1, 2, (), 0, [])
assert join(1, 2, 3, 4, y=5, last=6, x=7) == (1, 2, (3, 4), 6, [("y", 5), ("x", 7)])
