def f(flag):
    if flag:
\
        x = 1
    else:
        x = 2
    x += 1  # |x
    return x


assert (f(True), f(False)) == (2, 3)
