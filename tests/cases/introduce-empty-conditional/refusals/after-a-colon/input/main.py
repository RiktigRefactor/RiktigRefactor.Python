def f(x):
    if x: return 1  # |return
    return x


assert f(1) == 1
