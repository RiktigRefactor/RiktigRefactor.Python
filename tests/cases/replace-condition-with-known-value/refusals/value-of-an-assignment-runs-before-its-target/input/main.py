def f(x):
    found = {}
    if x is None:
        found[x is None] = (x := 5)  # [x is None]
    return found


assert f(None) == {False: 5}
