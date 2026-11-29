def describe(points):
    if points > 3:
        return "Deuce"  # ["Deuce"]
    return "Love"


def fallback():
    return "Deuce"


assert describe(5) == "Deuce"
assert describe(0) == "Love"
assert fallback() == "Deuce"
