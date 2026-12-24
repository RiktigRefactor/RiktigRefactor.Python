seen = []


def note(name, value):
    seen.append(name)
    return value


def run(a, b, c):
    seen.clear()
    if (note("a", a) and note("b", b)):
        if note("c", c):
            seen.append("body")
    return seen[:]


assert run(1, 1, 1) == ["a", "b", "c", "body"]
assert run(0, 1, 1) == ["a"]
assert run(1, 0, 1) == ["a", "b"]
assert run(1, 1, 0) == ["a", "b", "c"]
