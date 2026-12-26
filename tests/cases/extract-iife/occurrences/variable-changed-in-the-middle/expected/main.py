def report(a, b, log):
    total = lambda a, b: a + b
    log.append(total(a, b))
    a = a * 2
    log.append(total(a, b))
    return total(a, b)


seen = []
assert report(1, 2, seen) == 4
assert seen == [3, 4]
