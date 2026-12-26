def endgame(first):
    lead = 1
    if first:
        return first
    return lead, first  # |lead


def score(first):
    lead, result = endgame(first)
    return result


assert score((5, 6)) == 6
