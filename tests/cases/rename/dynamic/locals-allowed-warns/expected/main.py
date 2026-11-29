def f():
    y = 2
    seen = len(locals())
    return y + seen


assert f() == 3
