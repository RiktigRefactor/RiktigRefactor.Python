def f(kind):
    log = []
    if kind is None:
        if True:
            log.append("none")
    return log


assert f(None) == ["none"]
assert f(1) == []
