def steps(start, log):
    size = start + 1
    unit = size
    log.append(unit)
    for _ in range(2):
        log.append(unit)
    size = 0


seen = []
steps(1, seen)
assert seen == [2, 2, 2]
