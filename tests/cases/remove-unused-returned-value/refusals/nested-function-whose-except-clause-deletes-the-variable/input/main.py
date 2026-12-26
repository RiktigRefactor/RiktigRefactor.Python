def endgame(first):
    def parse():
        nonlocal first
        try:
            first = int(first)
        except ValueError as first:
            pass

    parse()
    result = "Win"
    return first, result  # |first


def score(first):
    lead, result = endgame(first)
    return result


try:
    score("five")
except NameError:
    pass
else:
    raise AssertionError
