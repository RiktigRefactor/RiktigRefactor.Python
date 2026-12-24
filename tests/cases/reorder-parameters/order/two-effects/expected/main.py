trace = []


def noted(value):
    trace.append(value)
    return value


def join(b, a):
    return a, b


assert join(a=noted(1), b=noted(2)) == (1, 2)
assert trace == [1, 2]
