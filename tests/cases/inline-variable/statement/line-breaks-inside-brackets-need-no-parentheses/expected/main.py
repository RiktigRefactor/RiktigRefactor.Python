def score(points):
    return {
        0: "Love-All",
        1: "Fifteen-All",
    }.get(points, "Deuce")


assert [score(0), score(3)] == ["Love-All", "Deuce"]
