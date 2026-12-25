def f(x, limits):
    if x is None:
        if x is not None and limits[x].low < 5:  # [x is not None and limits[x].low < 5]
            return "low"
        return "none"
    return "some"


assert f(None, {}) == "none"
assert f(1, {}) == "some"
