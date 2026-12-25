def f(x, flag):
    if flag is not None:
        y = 1
    if x is None:
        if y is None and x is not None:  # [y is None and x is not None]
            return 1
    return 2


try:
    f(None, None)
except UnboundLocalError:
    pass
else:
    raise AssertionError
