calls = []


def record():
    first = second = calls.append(1), "done"
    return first, second


assert record() == ((None, "done"), (None, "done"))
assert calls == [1]
