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
    current = None
    log.append("after")
    # ]
    return log, current


assert f() == (["closed", "after"], None)
