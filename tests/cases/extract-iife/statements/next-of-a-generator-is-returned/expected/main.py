log = []


class Res:
    def __init__(self, n):
        self.n = n

    def __del__(self):
        log.append(f"free {self.n}")


def f():
    g = (Res(i) for i in range(1, 2))
    def _extracted1(g):
        a = next(g)
        return a
    a = _extracted1(g)
    log.append("after")


f()

print(log)
assert log == ["after", "free 1"]
