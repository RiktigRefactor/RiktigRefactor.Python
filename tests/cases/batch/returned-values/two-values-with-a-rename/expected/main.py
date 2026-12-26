def ending(first, second):
    lead = "ahead" if first > second else "behind"
    size = 3
    result = "Win, " + lead
    return result, size


def score(first, second):
    result, size = ending(first, second)
    return result


print(score(4, 1), score(1, 4))
