def score(points):
    result = {  # |result
        0: "Love-All",
        1: "Fifteen-All",
    }.get(points, "Deuce")
    return result


assert [score(0), score(3)] == ["Love-All", "Deuce"]
