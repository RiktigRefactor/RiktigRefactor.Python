calls = []


def log(value):
    calls.append(value)
    return value


def pair(first, second):
    return [first, second]


def run():
    return pair(second=log("b"), first=log("a"))  # |pair


assert run() == ["a", "b"]
assert calls == ["b", "a"]
