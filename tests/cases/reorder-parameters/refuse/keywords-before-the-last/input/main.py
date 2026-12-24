def join(a, **others):  # |join
    return a, others


assert join(1, b=2) == (1, {"b": 2})
