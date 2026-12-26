def endgame(first):
    lead = 1
    return lead, first  # |lead


def score(first):
    lead, *results = endgame(first)
    return results


assert score(3) == [3]
