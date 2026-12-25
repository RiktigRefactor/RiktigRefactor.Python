def f(x):
    if x is None:
        x = 1
        return x is None  # [x is None]
    return None


assert f(None) is False
