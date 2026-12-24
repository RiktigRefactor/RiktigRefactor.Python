def names(a, b):  # |names
    return list(locals())


assert names(1, 2) == ["a", "b"]
