def f():
    size = 1
    size = 2  # |size
    return size


assert f() == 2
