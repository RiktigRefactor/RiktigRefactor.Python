def f():
    value = 1
    show = lambda: value
    value = 2  # |value
    return show(), value


assert f() == (2, 2)
