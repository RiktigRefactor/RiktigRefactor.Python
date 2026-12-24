log = []


class Res:
    def __init__(self, n):
        self.n = n

    def __del__(self):
        log.append("free %d" % self.n)


def f():
    # [
    r = []
    r += map(Res, [1])
    # ]
    log.append("after")


f()

assert log == ["after", "free 1"]
