def f(k):
    class C:
        k = 2
        g = lambda: k  # [lambda: k]

    return C.g()


assert f(7) == 7
