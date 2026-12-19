def f(x):  # |x
    return f"{x + # c
 1 # d
=}"


assert f(3).startswith("x + ") and f(3).endswith("\n=4")
