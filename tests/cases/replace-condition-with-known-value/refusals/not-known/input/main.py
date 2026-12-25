def f(x, y):
    if x is None:
        if y is None:  # [y is None]
            return "both"
        return "x"
    return "no"


assert f(None, 1) == "x"
