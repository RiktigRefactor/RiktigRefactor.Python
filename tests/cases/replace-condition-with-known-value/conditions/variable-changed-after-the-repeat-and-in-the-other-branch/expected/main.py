def f(x):
    if x is not None:
        x = None
    else:
        if True:
            x = 5
    return x


assert f(None) == 5
assert f(1) is None
