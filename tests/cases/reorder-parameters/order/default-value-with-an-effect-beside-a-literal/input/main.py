trace = []


def noted(value):
    trace.append(value)
    return value


def join(a=noted(1), b=2):  # |join
    return a, b


assert join() == (1, 2)
assert join(3) == (3, 2)
assert trace == [1]
