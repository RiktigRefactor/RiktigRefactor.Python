def endgame():
    lead = 1
    later = lambda first=(yield "x"), second=(yield "y"): 0
    return lead, 2  # |lead


def score():
    lead, result = endgame()
    return result


assert score() == "y"
