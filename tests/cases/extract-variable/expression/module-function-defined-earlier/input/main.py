trace = []


def describe(value):
    trace.append("describe")
    return f"value {value}"


def compute(value):
    trace.append("compute")
    return value * 2


def report(value):
    return describe(compute(value))  # [compute(value)]


assert report(4) == "value 8"
assert trace == ["compute", "describe"]
