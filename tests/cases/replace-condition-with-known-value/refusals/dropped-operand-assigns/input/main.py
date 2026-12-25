def f(x):
    y = "before"

    def g():
        if x is None:
            return 0
        return 1

    if x is None:
        if x is not None and (y := g()):  # [x is not None and (y := g())]
            return 1
    return y


assert f(None) == "before"
