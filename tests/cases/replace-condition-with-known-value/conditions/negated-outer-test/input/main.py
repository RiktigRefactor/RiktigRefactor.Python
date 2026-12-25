def f(x, y):
    if not (x is None or y is None):
        return x is None  # [x is None]
    return "none"


assert f(1, 2) is False
assert f(None, 2) == "none"
