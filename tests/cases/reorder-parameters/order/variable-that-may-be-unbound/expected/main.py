trace = []


def noted(value):
    trace.append(value)
    return value


def join(b, a):
    return a, b


def call(is_bound):
    if is_bound:
        value = 1
    return join(a=value, b=noted(2))


assert call(True) == (1, 2)
try:
    call(False)
except UnboundLocalError:
    assert trace == [2]
else:
    raise AssertionError
