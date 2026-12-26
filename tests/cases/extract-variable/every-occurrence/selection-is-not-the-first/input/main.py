def label(size, log):
    log.append(size)
    if size > 1:
        log.append((size))  # [size]
    return ( size ) + 0


seen = []
assert label(3, seen) == 3
assert seen == [3, 3]
