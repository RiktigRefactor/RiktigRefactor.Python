TIE_NAMES = {0: "Love-All", 1: "Fifteen-All", 2: "Thirty-All"}


def tie_score(points):
    return TIE_NAMES.get(points, "Deuce")


assert tie_score(1) == "Fifteen-All"
assert tie_score(3) == "Deuce"
