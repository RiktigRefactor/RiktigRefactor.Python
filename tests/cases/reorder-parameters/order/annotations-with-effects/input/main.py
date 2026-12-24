trace = []


def noted(value):
    trace.append(value)
    return value


def join(a: noted(1), b: noted(2)):  # |join
    return a, b


assert join(1, 2) == (1, 2)
assert trace in ([1, 2], [])
