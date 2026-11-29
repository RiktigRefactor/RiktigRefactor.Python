DEUCE = "Deuce"


def describe(points):
    if points > 3:
        return DEUCE
    return "Love"


def fallback():
    return DEUCE


assert describe(5) == "Deuce"
assert describe(0) == "Love"
assert fallback() == "Deuce"
