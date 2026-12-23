log = []


class Res:
    def __init__(self, n):
        self.n = n

    def __del__(self):
        log.append("free %d" % self.n)


class Holder:
    def __getattr__(self, name):
        return Res(1)


def f():
    h = Holder()
    # [
    r = h.anything
    # ]
    log.append("after")


f()

assert log == ["after", "free 1"]
