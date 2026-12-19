def extracted(log, value):
    log.append(value)

def record(log, value):
    extracted(log, value)


log = []
record(log, 1)
assert log == [1]
