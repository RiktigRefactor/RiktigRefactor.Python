log = []

R = type("R", (), {"__d" + "el__": lambda self: log.append("freed")})


def f():
    x = R()
    # [
    x = 0
    log.append("after")
    # ]
    return x


f()
assert log == ["freed", "after"]
