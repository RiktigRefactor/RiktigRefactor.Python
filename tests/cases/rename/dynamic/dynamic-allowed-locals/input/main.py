def f():
    x = 2  # |x
    return x + len(locals()) * 0


assert f() == 2
