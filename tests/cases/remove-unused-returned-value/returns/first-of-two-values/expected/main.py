def endgame(first, second):
    lead = "ahead" if first > second else "behind"
    result = "Win, " + lead
    return result


def score(first, second):
    result = endgame(first, second)
    return result


assert score(5, 3) == "Win, ahead"
