def describe(points):
    print("Deuce")  # ["Deuce"]
    if points > 3:
        return "Deuce"
    return "Love"


assert describe(5) == "Deuce"
assert describe(0) == "Love"
