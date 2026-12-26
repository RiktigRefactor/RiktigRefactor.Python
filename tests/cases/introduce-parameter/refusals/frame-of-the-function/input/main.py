def names(first):
    return sorted(vars())  # [vars()]


assert names(1) == ["first"]
