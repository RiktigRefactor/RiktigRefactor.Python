trace = []


def noted(value):
    trace.append(value)
    return value


def join(a, b, *rest):  # |join
    return a, b, rest


assert join(noted(1), noted(2), 3) == (1, 2, (3,))
assert trace == [1, 2]
