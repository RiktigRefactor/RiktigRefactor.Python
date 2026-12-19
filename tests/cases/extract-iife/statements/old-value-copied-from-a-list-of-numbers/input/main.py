def f():
    x = [1, 2].copy()
    # [
    x = None
    print("after", x)
    # ]
    return x


assert f() is None
