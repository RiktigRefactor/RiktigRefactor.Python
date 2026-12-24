trace = []


def noted(value):
    trace.append(value)
    return value


def join(a, b):  # |join
    return a, b


def call(pairs):
    first = 0
    first = 1
    results = [join(first, noted(2))]
    for left, _ in pairs:
        results.append(join(left, noted(4)))
    return results + [join(number, noted(6)) for number in [5]]


assert call([(3, 0)]) == [(1, 2), (3, 4), (5, 6)]
assert trace == [2, 4, 6]
