trace = []


def noted(value):
    trace.append(value)
    return value


def join(c, a, b):
    return a, b, c


def call(x):
    return join(a=noted(1), b=noted(2), c=noted(3)), join(a=noted(4), b=x, c=noted(5)), join(7, noted(6), x)


assert call(0) == ((1, 2, 3), (4, 0, 5), (6, 0, 7))
assert trace == [1, 2, 3, 4, 5, 6]
