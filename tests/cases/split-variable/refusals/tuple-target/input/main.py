def f():
    a = 0
    a, b = 1, 2  # |a
    return a + b


assert f() == 3
