def numbers(log):
    try:
        yield 1
        yield 2
    finally:
        log.append("closed")


def f(wanted):
    log = []
    # [
    if wanted:
        suspended = numbers(log)
        next(suspended)
    # ]
    log.append("after")
    return list(log)


assert f(True) == ["after"]
assert f(False) == ["after"]
