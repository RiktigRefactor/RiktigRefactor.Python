def f(a, b):
    if a:  # |if
        if b:
            return 1
    return 2


assert f(1, 1) == 1
assert f(1, 0) == 2
