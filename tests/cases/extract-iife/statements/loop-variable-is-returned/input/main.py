log = []


class Res:
    def __init__(self, n):
        self.n = n

    def __del__(self):
        log.append("free %d" % self.n)


def f():
    lst = [Res(1)]
    # [
    r = None
    for r in lst:
        pass
    lst.clear()
    # ]
    log.append("after")


f()

assert log == ["after", "free 1"]
