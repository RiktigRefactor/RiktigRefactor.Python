log = []


def with_finalizer(cls):
    setattr(cls, "__del__", lambda self: log.append("freed"))
    return cls


@with_finalizer
class R:
    pass


def f():
    x = R()
    # [
    x = 0
    log.append("after")
    # ]
    return x


f()
assert log == ["freed", "after"]
