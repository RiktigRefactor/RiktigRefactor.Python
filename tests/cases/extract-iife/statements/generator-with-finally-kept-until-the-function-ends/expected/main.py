def numbers(log):
    try:
        yield 1
        yield 2
    finally:
        log.append("closed")


def f():
    log = []
    def _extracted1(log):
        suspended = numbers(log)
        first = next(suspended)
        return suspended, first
    suspended, first = _extracted1(log)
    log.append("after")
    return list(log), first


assert f() == (["after"], 1)
