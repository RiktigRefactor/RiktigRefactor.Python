def endgame(first):
    lead = 1
    yield first
    return lead, first  # |lead


def score(first):
    lead, result = endgame(first), 2
    return next(lead)


assert score(3) == 3
