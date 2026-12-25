def f(x):
    if x is None:
        return not(True)
    return 1


assert f(None) is False
