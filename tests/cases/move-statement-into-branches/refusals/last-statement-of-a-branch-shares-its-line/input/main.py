def f(flag):
    x = 0
    if flag:
        y = 1; x = y
    else:
        x = 2
    x += 1  # |x
    return x


assert (f(True), f(False)) == (2, 3)
