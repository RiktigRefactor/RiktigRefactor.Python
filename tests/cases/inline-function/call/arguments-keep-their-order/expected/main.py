calls = []


def log(value):
    calls.append(value)
    return value


def pair(first, second):
    return [first, second]


def run():
    second = log("b")
    first = log("a")
    return [first, second]


assert run() == ["a", "b"]
assert calls == ["b", "a"]
