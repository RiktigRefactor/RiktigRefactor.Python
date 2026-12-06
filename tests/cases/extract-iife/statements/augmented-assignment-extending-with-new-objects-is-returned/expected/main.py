log = []


class Res:
    def __init__(self, n):
        self.n = n

    def __del__(self):
        log.append(f"free {self.n}")


def f():
    def _extracted1():
        r = []
        r += map(Res, [1])
        return r
    r = _extracted1()
    log.append("after")


f()

print(log)
assert log == ["after", "free 1"]
