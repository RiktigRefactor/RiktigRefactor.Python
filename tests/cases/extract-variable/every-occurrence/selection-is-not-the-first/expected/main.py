def label(size, log):
    unit = size
    log.append(unit)
    if unit > 1:
        log.append((unit))
    return ( unit ) + 0


seen = []
assert label(3, seen) == 3
assert seen == [3, 3]
