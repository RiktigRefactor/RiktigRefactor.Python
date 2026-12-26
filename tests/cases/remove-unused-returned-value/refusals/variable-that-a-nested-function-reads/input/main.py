def endgame(first):
    lead = 1
    return lead, first  # |lead


def score(first):
    lead, result = endgame(first)
    return (lambda: result + lead)()


assert score(3) == 4
