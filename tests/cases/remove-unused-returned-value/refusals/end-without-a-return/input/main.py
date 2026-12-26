def endgame(first):
    lead = 1
    if first:
        return lead, first  # |lead


def score(first):
    lead, result = endgame(first)
    return result


try:
    score(0)
except TypeError:
    raised = True
else:
    raised = False
assert raised and score(1) == 1
