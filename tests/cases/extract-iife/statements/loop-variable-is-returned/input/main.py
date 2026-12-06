log = []


class Res:
    def __init__(self, n):
        self.n = n

    def __del__(self):
        log.append(f"free {self.n}")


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

print(log)
assert log == ["after", "free 1"]
