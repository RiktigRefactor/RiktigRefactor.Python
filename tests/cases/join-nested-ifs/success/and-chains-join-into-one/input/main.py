seen = []


def note(name, value):
    seen.append(name)
    return value


def run(a, b, c, d):
    seen.clear()
    if note("a", a) and note("b", b):  # |if
        if note("c", c) and note("d", d):
            seen.append("body")
    return seen[:]


assert run(1, 1, 1, 1) == ["a", "b", "c", "d", "body"]
assert run(0, 1, 1, 1) == ["a"]
assert run(1, 1, 0, 1) == ["a", "b", "c"]
assert run(1, 1, 1, 0) == ["a", "b", "c", "d"]
