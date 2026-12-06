log = []


class Res:
    def __init__(self, n):
        self.n = n

    def __del__(self):
        log.append(f"free {self.n}")


def f():
    lst = [Res(1)]
    def _extracted1(lst):
        r = None
        for r in lst:
            pass
        lst.clear()
        return r
    r = _extracted1(lst)
    log.append("after")


f()

print(log)
assert log == ["after", "free 1"]
