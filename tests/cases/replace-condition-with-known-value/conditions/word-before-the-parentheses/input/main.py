def f(x):
    if x is None:
        return not(x is None)  # [(x is None)]
    return 1


assert f(None) is False
