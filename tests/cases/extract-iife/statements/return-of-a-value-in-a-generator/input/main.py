def numbers(stop):
    yield 1
    # [
    if stop:
        return "stopped"
    return "ended"
    # ]


def results(stop):
    result = yield from numbers(stop)
    yield result


assert list(results(True)) == [1, "stopped"]
assert list(results(False)) == [1, "ended"]
