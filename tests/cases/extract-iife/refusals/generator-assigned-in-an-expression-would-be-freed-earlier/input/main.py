def numbers(log):
    try:
        yield 1
        yield 2
    finally:
        log.append("closed")


def f():
    log = []
    first = next(suspended := numbers(log))  # [next(suspended := numbers(log))]
    log.append("after")
    return list(log), first


assert f() == (["after"], 1)
