log = []


def _freed(self):
    log.append("freed")


class R:
    __del__ = _freed


def f():
    x = R()
    # [
    x = 0
    log.append("after")
    # ]
    return x


f()
assert log == ["freed", "after"]
