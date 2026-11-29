calls = []


def record():
    value = calls.append(1), "done"  # |value
    first = second = value
    return first, second


assert record() == ((None, "done"), (None, "done"))
assert calls == [1]
