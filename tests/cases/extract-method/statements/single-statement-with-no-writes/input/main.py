def process(log, value):
    log.append(value * 2)  # [log.append(value * 2)]
    return len(log)


entries = []
assert process(entries, 4) == 1
assert entries == [8]
