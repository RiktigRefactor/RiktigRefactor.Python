def f(x, y):
    if x is None and y is None:
        return 0
    else:
        return x is None  # [x is None]


assert f(None, 1) is True
