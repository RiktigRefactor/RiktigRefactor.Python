trace = []


def noted(value):
    trace.append(value)
    return value


def join(b, a):
    return a, b


def call(pairs):
    first = 0
    first = 1
    results = [join(noted(2), first)]
    for left, _ in pairs:
        results.append(join(noted(4), left))
    return results + [join(noted(6), number) for number in [5]]


assert call([(3, 0)]) == [(1, 2), (3, 4), (5, 6)]
assert trace == [2, 4, 6]
