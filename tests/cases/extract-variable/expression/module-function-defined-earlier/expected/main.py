trace = []


def describe(value):
    trace.append("describe")
    return f"value {value}"


def compute(value):
    trace.append("compute")
    return value * 2


def report(value):
    doubled = compute(value)
    return describe(doubled)


assert report(4) == "value 8"
assert trace == ["compute", "describe"]
