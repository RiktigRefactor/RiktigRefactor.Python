def endgame(first, second):
    lead = first - second
    result = "Win" if lead > 1 else "Advantage"
    return lead, result  # |lead


def score(first, second):
    lead, result = endgame(first, second)
    return result


assert score(5, 3) == "Win"
