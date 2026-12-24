trace = []


def noted(value):
    trace.append(value)
    return value


def join(a, b, /):  # |join
    return a, b


assert join(noted(1), noted(2)) == (1, 2)
assert sorted(trace) == [1, 2]
