def f(value):
    if value is None:
        a = True
    else:
        a = False
    return a


assert f(None) is True
assert f(1) is False
