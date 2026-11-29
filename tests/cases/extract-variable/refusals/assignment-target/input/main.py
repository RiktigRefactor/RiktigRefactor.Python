trace = []


def index():
    trace.append("index")
    return 0


def value():
    trace.append("value")
    return 5


def store(items):
    items[index()] = value()  # [index()]
    return items


assert store([1]) == [5]
assert trace == ["value", "index"]
