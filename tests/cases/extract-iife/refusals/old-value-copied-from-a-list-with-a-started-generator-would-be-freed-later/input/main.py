log = []


def numbers():
    try:
        yield 1
        yield 2
    finally:
        log.append("freed")


def started():
    generator = numbers()
    next(generator)
    return generator


def f():
    x = [started()].copy()
    # [
    x = None
    log.append("after")
    # ]


f()

print(log)
assert log == ["freed", "after"]
