trace = []


def read(name, value):
    trace.append(name)
    return value


def pay(hours):
    get_age = lambda: read("age", 70)
    return read("rate", 2) * hours + (get_age)()


assert pay(3) == 76
assert trace == ["rate", "age"]
