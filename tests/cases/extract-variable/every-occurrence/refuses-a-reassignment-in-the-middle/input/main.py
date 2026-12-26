def report(size, log):
    log.append(size)  # [size]
    size = size * 2
    log.append(size)


seen = []
report(1, seen)
assert seen == [1, 2]
