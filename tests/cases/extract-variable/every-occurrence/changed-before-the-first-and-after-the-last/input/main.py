def steps(start, log):
    size = start + 1
    log.append(size)  # [size]
    for _ in range(2):
        log.append(size)
    size = 0


seen = []
steps(1, seen)
assert seen == [2, 2, 2]
