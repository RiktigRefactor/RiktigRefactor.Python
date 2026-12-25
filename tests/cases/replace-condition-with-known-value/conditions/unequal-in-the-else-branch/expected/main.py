def f(kind):
    if kind == "night":
        return 0
    else:
        if True:
            return 35


assert f("night") == 0
assert f("day") == 35
