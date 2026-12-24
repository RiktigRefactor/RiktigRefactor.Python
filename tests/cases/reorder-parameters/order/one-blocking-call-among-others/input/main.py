trace = []


def noted(value):
    trace.append(value)
    return value


def join(a, b, /):  # |join
    return a, b


assert join(3, 4) == (3, 4)
assert join(noted(1), noted(2)) == (1, 2)
assert join(noted(5), 6) == (5, 6)
assert trace == [1, 2, 5]
