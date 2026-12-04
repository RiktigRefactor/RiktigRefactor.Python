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
    # [
    log.append("before")
    current = None
    # ]
    log.append("after")
    return log


assert f() == ["before", "closed", "after"]
