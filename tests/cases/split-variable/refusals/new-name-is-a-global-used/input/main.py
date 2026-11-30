limit = 100


def f():
    size = 1
    size = 2  # |size
    return size + limit


assert f() == 102
