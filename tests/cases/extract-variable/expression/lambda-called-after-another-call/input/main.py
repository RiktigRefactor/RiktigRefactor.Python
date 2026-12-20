trace = []


def read(name, value):
    trace.append(name)
    return value


def pay(hours):
    return read("rate", 2) * hours + (lambda: read("age", 70))()  # [lambda: read("age", 70)]


assert pay(3) == 76
assert trace == ["rate", "age"]
