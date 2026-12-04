def numbers(log):
    try:
        yield 1
        yield 2
    finally:
        log.append("closed")


def f():
    log = []
    for index in range(2):
        # [
        current = numbers(log)
        next(current)
        log.append(index)
        # ]
    return list(log)


assert f() == [0, "closed", 1]
