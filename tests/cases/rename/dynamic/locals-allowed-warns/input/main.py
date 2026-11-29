def f():
    x = 2  # |x
    seen = len(locals())
    return x + seen


assert f() == 3
