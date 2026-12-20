def f():
    x = [1, 2].copy()
    def _extracted1():
        x = None
        print("after", x)
        return x
    x = _extracted1()
    return x


assert f() is None
