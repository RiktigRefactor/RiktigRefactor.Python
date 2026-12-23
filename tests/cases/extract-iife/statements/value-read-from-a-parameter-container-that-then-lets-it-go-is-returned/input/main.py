log = []


class Res:
    def __init__(self, n):
        self.n = n

    def __del__(self):
        log.append("free %d" % self.n)


def f(box):
    # [
    r = box[0]
    box.clear()
    # ]
    log.append("after")


f([Res(1)])

assert log == ["after", "free 1"]
