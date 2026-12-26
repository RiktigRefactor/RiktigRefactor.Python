def endgame(first, second):
    lead = "ahead" if first > second else "behind"
    size = 3
    result = "Win, " + lead
    return lead, result, size


def score(first, second):
    lead, result, size = endgame(first, second)
    return result


print(score(4, 1), score(1, 4))
