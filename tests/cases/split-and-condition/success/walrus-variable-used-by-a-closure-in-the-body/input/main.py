def readers(values):
    result = []
    for value in values:
        if (half := value // 2) and (rest := value - half):  # |if
            result.append(lambda: (half, rest))
    return [read() for read in result]


assert readers([4, 1, 7]) == [(3, 4), (3, 4)]
