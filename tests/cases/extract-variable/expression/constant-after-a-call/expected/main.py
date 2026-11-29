trace = []


def measure(value):
    trace.append("measure")
    return value


def with_tax(value):
    tax_rate = 1.25
    return measure(value) * tax_rate


assert with_tax(8) == 10.0
assert trace == ["measure"]
