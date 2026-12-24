trace = []


def noted(value):
    trace.append(value)
    return value


def join(b=2, a=noted(1)):
    return a, b


assert join() == (1, 2)
assert join(a=3) == (3, 2)
assert trace == [1]
