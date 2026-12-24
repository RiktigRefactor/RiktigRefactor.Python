trace = []


def noted(value):
    trace.append(value)
    return value


def join(a, b, c):  # |join
    return a, b, c


assert join(b=noted(2), c=noted(3), a=noted(1)) == (1, 2, 3)
assert join(noted(1), c=noted(3), b=noted(2)) == (1, 2, 3)
assert join(noted(1), noted(2), c=noted(3)) == (1, 2, 3)
assert trace == [2, 3, 1, 1, 3, 2, 1, 2, 3]
