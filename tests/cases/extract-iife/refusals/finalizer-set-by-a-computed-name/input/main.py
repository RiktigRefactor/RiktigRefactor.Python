log = []


class R:
    pass


setattr(R, "_".join(["", "", "del", "", ""]), lambda self: log.append("freed"))


def f():
    x = R()
    # [
    x = 0
    log.append("after")
    # ]
    return x


f()
assert log == ["freed", "after"]
