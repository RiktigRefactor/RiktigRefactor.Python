def endgame(first):
    lead = "ahead"
    return first


def score():
    _ = 0
    first = endgame(1)
    second = endgame(2)
    return first + second


assert score() == 3
