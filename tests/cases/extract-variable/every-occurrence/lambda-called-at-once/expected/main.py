def report(a, b, log):
    add = lambda a, b: a + b
    log.append((add)(a, b))
    a = a * 2
    log.append((add)(a, b))


seen = []
report(1, 2, seen)
assert seen == [3, 4]
