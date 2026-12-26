def first_of(function):
    return lambda first: function(first)[::-1]


@first_of
def endgame(first):
    lead = 1
    return lead, first  # |lead


def score(first):
    lead, result = endgame(first)
    return result


assert score(3) == 1
