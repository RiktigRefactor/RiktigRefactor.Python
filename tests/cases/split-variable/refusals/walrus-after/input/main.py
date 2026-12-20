def f():
    n = 1
    n = 2  # |n
    if (n := n + 5) > 3:
        pass
    return n


assert f() == 7
