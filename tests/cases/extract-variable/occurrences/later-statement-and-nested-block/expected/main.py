def describe(points):
    shared = "Deuce"
    log.append(shared)
    if points > 3:
        return shared
    return "Love"


log = []
assert describe(5) == "Deuce"
assert describe(0) == "Love"
assert log == ["Deuce", "Deuce"]
