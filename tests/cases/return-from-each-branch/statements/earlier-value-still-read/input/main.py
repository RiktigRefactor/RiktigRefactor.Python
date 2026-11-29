def tie_score(points):
    return {0: "Love-All", 1: "Fifteen-All"}.get(points, "Deuce")


def running_score(points, result):
    return result + str(points)


def score(points, is_tie, is_endgame):
    result = ""
    if is_tie:
        result = tie_score(points)
    elif is_endgame:
        result = "Win"
    else:
        result = running_score(points, result)
    return result  # |result


assert score(0, True, False) == "Love-All"
assert score(9, False, True) == "Win"
assert score(3, False, False) == "3"
