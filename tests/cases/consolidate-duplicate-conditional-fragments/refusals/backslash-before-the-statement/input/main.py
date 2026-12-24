def f(flag):
    if flag:  # |if
        \
        x = 1
    else:
        \
        x = 1
    return x


assert f(True) == f(False) == 1
