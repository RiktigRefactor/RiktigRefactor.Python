def f(x):
    if x is None:
        check = lambda: x is None  # [x is None]
    else:
        check = None
    x = 1
    return check and check()


assert f(None) is False
