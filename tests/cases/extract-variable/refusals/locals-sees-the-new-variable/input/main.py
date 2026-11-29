def names(x):
    y = x * 2  # [x * 2]
    return sorted(locals())


assert names(1) == ["x", "y"]
