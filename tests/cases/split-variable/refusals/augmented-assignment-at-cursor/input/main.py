def f():
    x = 1
    x += 1  # |x
    return x


assert f() == 2
