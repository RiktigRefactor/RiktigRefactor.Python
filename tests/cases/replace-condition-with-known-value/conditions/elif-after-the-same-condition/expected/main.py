def f(x, y):
    if x is None and y is None:
        return "both"
    elif x is None:
        return "x"
    elif y is None or not False:
        return "y"
    else:
        return "never"


assert f(None, None) == "both"
assert f(None, 1) == "x"
assert f(1, None) == "y"
