def endgame(first):
    lead = 1
    return lead, first  # |lead


def score(first):
    pair = endgame(first)
    return pair[1]


assert score(3) == 3
