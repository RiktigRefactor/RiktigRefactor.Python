def report(size, log):
    log.append(size)  # [size]
    for step in range(2):
        log.append(size)
        size = step + 5


seen = []
report(1, seen)
assert seen == [1, 1, 5]
