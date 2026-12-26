def doubled(sizes):
    found = []
    for size in sizes:
        unit = size
        found.append(unit)
        found.append(unit)
    return found


assert doubled([1, 2]) == [1, 1, 2, 2]
