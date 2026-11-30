def f(a, b):
    if a and b:  # |if
        return 1
    return 2


assert f(1, 1) == 1
assert f(1, 0) == 2
