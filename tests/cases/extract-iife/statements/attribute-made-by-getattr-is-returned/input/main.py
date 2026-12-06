log = []


class Res:
    def __init__(self, n):
        self.n = n

    def __del__(self):
        log.append(f"free {self.n}")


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

print(log)
assert log == ["after", "free 1"]
