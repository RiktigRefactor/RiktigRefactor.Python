log = []


def endgame(first):
    return log.append(first), first  # |log


def score(first):
    lead, result = endgame(first)
    return result


assert score(3) == 3
assert log == [3]
