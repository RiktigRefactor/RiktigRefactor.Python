log = []


class Res:
    def __init__(self, n):
        self.n = n

    def __del__(self):
        log.append(f"free {self.n}")


def f(box):
    # [
    r = box[0]
    box.clear()
    # ]
    log.append("after")


f([Res(1)])

print(log)
assert log == ["after", "free 1"]
