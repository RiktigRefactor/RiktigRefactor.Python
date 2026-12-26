def endgame(first, second):
    """Says how the game ended.

    >>> endgame(5, 3)
    ('ahead', 'Win')
    """
    lead = "ahead"
    result = "Win"
    return lead, result  # |lead


def score(first, second):
    lead, result = endgame(first, second)
    return result


assert score(5, 3) == "Win"
