def endgame(first, second):
    lead = first - second
    result = "Win" if lead > 1 else "Advantage"
    return result


def score(first, second):
    result = endgame(first, second)
    return result


assert score(5, 3) == "Win"
