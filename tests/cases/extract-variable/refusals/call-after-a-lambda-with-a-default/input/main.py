trace = []


def read(name, value):
    trace.append(name)
    return value


def apply(function, value):
    return function() + value


def pay():
    return apply(lambda rate=read("rate", 2): rate, read("age", 70))  # [read("age", 70)]


assert pay() == 72
assert trace == ["rate", "age"]
