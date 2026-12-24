def join(a, b, /, c, **others):  # |join
    return a, b, c, others


assert join(1, 2, 3) == (1, 2, 3, {})
assert join(1, 2, c=3, a=4, b=5) == (1, 2, 3, {"a": 4, "b": 5})
