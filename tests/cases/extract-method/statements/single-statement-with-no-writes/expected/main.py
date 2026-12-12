def record(log, value):
    log.append(value * 2)

def process(log, value):
    record(log, value)
    return len(log)


entries = []
assert process(entries, 4) == 1
assert entries == [8]
