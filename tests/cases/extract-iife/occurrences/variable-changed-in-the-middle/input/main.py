def report(a, b, log):
    log.append(a + b)  # [a + b]
    a = a * 2
    log.append(a + b)
    return a + b


seen = []
assert report(1, 2, seen) == 4
assert seen == [3, 4]
