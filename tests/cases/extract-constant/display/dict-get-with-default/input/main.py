def tie_score(points):
    return {0: "Love-All", 1: "Fifteen-All", 2: "Thirty-All"}.get(points, "Deuce")  # [{0: "Love-All", 1: "Fifteen-All", 2: "Thirty-All"}]


assert tie_score(1) == "Fifteen-All"
assert tie_score(3) == "Deuce"
