def f():
    x = 2  # |x
    locals()
    return eval("x")


assert f() == 2
