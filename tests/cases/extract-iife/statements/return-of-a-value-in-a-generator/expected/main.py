def numbers(stop):
    yield 1
    def _extracted1(stop):
        if stop:
            return "stopped"
        return "ended"
    return _extracted1(stop)


def results(stop):
    result = yield from numbers(stop)
    yield result


assert list(results(True)) == [1, "stopped"]
assert list(results(False)) == [1, "ended"]
