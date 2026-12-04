def numbers(log):
    try:
        yield 1
        yield 2
    finally:
        log.append("closed")


def make(log):
    made = []
    made.append(numbers(log))
    return made


def f():
    log = []
    def _extracted1(log):
        suspended = make(log).pop()
        first = next(suspended)
        return suspended, first
    suspended, first = _extracted1(log)
    log.append("after")
    return list(log), first


assert f() == (["after"], 1)
