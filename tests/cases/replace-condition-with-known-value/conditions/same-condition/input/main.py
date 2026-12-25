def f(kind):
    log = []
    if kind is None:
        if kind is None:  # [kind is None]
            log.append("none")
    return log


assert f(None) == ["none"]
assert f(1) == []
