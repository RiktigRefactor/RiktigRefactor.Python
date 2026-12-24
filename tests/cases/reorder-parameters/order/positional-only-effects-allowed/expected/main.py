trace = []


def noted(value):
    trace.append(value)
    return value


def join(b, a, /):
    return a, b


assert join(noted(2), noted(1)) == (1, 2)
assert sorted(trace) == [1, 2]
