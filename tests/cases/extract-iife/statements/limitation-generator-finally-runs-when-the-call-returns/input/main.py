log = []


def numbers():
    try:
        yield 1
        yield 2
    finally:
        log.append("closed")


def first():
    items = numbers()
    value = next(items)
    # [
    items = None
    doubled = value * 2
    # ]
    assert log == ["closed"]
    return doubled


assert first() == 2
