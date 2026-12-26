def endgame(first, second):
    lead = "ahead" if first > second else "behind"
    result = "Win, " + lead
    return lead, result  # |lead


def score(first, second):
    lead, result = endgame(first, second)
    return result


assert score(5, 3) == "Win, ahead"
