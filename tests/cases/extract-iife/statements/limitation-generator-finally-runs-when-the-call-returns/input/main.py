def numbers():
    try:
        yield 1
        yield 2
    finally:
        pass


def first():
    items = numbers()
    value = next(items)
    # [
    items = None
    doubled = value * 2
    # ]
    return doubled


assert first() == 2
