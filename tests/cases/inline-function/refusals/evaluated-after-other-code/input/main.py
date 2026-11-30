calls = []


def record(name):
    calls.append(name)
    return name


def both():
    return record("a") + record("b")  # |record#2


assert both() == "ab"
assert calls == ["a", "b"]
