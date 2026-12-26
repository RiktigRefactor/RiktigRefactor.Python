def endgame(first):
    lead = "ahead"
    return lead, first  # |lead


def score():
    _ = 0
    _, first = endgame(1)
    _, second = endgame(2)
    return first + second


assert score() == 3
