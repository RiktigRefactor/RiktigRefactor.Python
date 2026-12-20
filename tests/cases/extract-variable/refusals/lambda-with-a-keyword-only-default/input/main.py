trace = []


def read(name, value):
    trace.append(name)
    return value


def pay():
    return read("rate", 2) + (lambda *, age=read("age", 70): age)()  # [lambda *, age=read("age", 70): age]


assert pay() == 72
assert trace == ["rate", "age"]
