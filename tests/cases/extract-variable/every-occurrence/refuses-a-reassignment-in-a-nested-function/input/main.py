def report(size, log):
    def grow():
        nonlocal size
        size += 1

    log.append(size)  # [size]
    grow()
    log.append(size)


seen = []
report(1, seen)
assert seen == [1, 2]
