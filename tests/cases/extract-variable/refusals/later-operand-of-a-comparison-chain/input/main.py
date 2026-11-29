trace = []


def high():
    trace.append("high")
    return 10


def in_range(low, x):
    return low < x < high()  # [high()]


assert not in_range(5, 1)
assert trace == []
