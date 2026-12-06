log = []


class Res:
    def __init__(self, n):
        self.n = n

    def __del__(self):
        log.append(f"free {self.n}")


def f():
    box = {"a": Res(1)}
    # [
    r = box["a"]
    del box["a"]
    # ]
    log.append("after")


f()

print(log)
assert log == ["after", "free 1"]
