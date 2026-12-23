log = []


class Res:
    def __init__(self, n):
        self.n = n

    def __del__(self):
        log.append("free %d" % self.n)


def f():
    g = (Res(i) for i in range(1, 2))
    # [
    a = next(g)
    # ]
    log.append("after")


f()

assert log == ["after", "free 1"]
