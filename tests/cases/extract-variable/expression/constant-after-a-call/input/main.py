trace = []


def measure(value):
    trace.append("measure")
    return value


def with_tax(value):
    return measure(value) * 1.25  # [1.25]


assert with_tax(8) == 10.0
assert trace == ["measure"]
