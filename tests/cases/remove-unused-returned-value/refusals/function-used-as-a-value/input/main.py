def endgame(first):
    lead = 1
    return lead, first  # |lead


def score(first):
    lead, result = endgame(first)
    return result


assert score(3) == 3
assert list(map(endgame, [4])) == [(1, 4)]
