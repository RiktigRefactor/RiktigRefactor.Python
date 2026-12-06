log = []


class Res:
    def __init__(self, n):
        self.n = n

    def __del__(self):
        log.append(f"free {self.n}")


def drop(b):
    b.clear()


def f():
    box = [Res(1)]
    def _extracted1(box):
        r = box[0]
        drop(box)
        return r
    r = _extracted1(box)
    log.append("after")


f()

print(log)
assert log == ["after", "free 1"]
