log = []
for a, b in [(0, 1), (1, 0), (1, 1)]:
    if a:
        if b: log.append((a, b)); log.append("both")

assert log == [(1, 1), "both"]
