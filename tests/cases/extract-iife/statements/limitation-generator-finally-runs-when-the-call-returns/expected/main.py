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
    def _extracted1(value):
        items = None
        doubled = value * 2
        return items, doubled
    items, doubled = _extracted1(value)
    assert log == ["closed"]
    return doubled


assert first() == 2
