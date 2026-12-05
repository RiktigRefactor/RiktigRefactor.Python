log = []


class Base:
    pass


class R(Base):
    pass


Base.__del__ = lambda self: log.append("freed")


def f():
    x = R()
    # [
    x = 0
    log.append("after")
    # ]
    return x


f()
assert log == ["freed", "after"]
