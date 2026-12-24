trace = []


def noted(value):
    trace.append(value)
    return value


def join(a, b, c):  # |join
    return a, b, c


def call(x):
    return join(noted(1), noted(2), noted(3)), join(noted(4), x, noted(5)), join(noted(6), x, 7)


assert call(0) == ((1, 2, 3), (4, 0, 5), (6, 0, 7))
assert trace == [1, 2, 3, 4, 5, 6]
