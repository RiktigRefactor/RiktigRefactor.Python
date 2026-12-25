def f(x):
    if x is not None:
        x = None
    else:
        if x is None:  # [x is None]
            x = 5
    return x


assert f(None) == 5
assert f(1) is None
