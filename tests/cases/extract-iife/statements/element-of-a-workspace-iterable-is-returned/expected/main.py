log = []


class Res:
    def __init__(self, n):
        self.n = n

    def __del__(self):
        log.append(f"free {self.n}")


class Holder:
    def __iter__(self):
        yield Res(1)


def f():
    h = Holder()
    def _extracted1(h):
        (r,) = h
        return r
    r = _extracted1(h)
    log.append("after")


f()

print(log)
assert log == ["after", "free 1"]
