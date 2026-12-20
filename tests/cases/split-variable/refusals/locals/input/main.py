def f():
    level = 1
    level = 2  # |level
    return locals()["level"]


assert f() == 2
