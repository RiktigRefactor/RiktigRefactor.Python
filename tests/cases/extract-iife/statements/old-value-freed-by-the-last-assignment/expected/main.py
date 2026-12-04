def numbers(log):
    try:
        yield 1
        yield 2
    finally:
        log.append("closed")


def f():
    log = []
    current = numbers(log)
    next(current)
    def _extracted1(log):
        log.append("before")
        current = None
        return current
    current = _extracted1(log)
    log.append("after")
    return log


assert f() == ["before", "closed", "after"]
