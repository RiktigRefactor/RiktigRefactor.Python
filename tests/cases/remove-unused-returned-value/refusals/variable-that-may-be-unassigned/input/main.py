def endgame(first):
    if first:
        lead = 1
    return lead, first  # |lead


def score(first):
    lead, result = endgame(first)
    return result


try:
    score(0)
except UnboundLocalError:
    raised = True
else:
    raised = False
assert raised
