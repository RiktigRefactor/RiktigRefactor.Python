def describe(points):
    log.append("Deuce")  # ["Deuce"]
    if points > 3:
        return "Deuce"
    return "Love"


log = []
assert describe(5) == "Deuce"
assert describe(0) == "Love"
assert log == ["Deuce", "Deuce"]
