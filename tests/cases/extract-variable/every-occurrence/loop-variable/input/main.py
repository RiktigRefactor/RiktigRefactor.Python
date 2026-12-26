def doubled(sizes):
    found = []
    for size in sizes:
        found.append(size)  # [size]
        found.append(size)
    return found


assert doubled([1, 2]) == [1, 1, 2, 2]
