def report(a, b, log):
    log.append((lambda a, b: a + b)(a, b))  # [lambda a, b: a + b]
    a = a * 2
    log.append((lambda a, b: a + b)(a, b))


seen = []
report(1, 2, seen)
assert seen == [3, 4]
