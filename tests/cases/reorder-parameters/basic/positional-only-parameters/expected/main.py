def join(b, a, /, c, **others):
    return a, b, c, others


assert join(2, 1, 3) == (1, 2, 3, {})
assert join(2, 1, c=3, a=4, b=5) == (1, 2, 3, {"a": 4, "b": 5})
