trace = []


def first():
    trace.append("first")
    return 1


def rest():
    trace.append("rest")
    return [2]


def call(f):
    return f(k=first(), *rest())  # [rest()]


assert call(lambda *args, k: (args, k)) == ((2,), 1)
assert trace == ["rest", "first"]
