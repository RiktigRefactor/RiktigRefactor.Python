def f():
    y = 2
    return y + len(locals()) * 0


assert f() == 2
