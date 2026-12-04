def numbers(log):
    try:
        yield 1
        yield 2
    finally:
        log.append("closed")


def f():
    log = []
    try:
        # [
        suspended = numbers(log)
        next(suspended)
        int("x")
        # ]
    except ValueError:
        pass
    log.append("after")
    return list(log)


assert f() == ["after"]
