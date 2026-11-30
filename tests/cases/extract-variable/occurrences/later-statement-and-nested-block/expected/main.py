def describe(points):
    shared = "Deuce"
    print(shared)
    if points > 3:
        return shared
    return "Love"


assert describe(5) == "Deuce"
assert describe(0) == "Love"
