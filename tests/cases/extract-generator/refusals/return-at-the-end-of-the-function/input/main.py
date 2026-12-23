def numbers():
    # [
    yield 1
    return "ended"
    # ]


def results():
    result = yield from numbers()
    yield result


assert list(results()) == [1, "ended"]
