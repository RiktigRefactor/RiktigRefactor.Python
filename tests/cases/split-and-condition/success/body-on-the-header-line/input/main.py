log = []
for a, b in [(0, 1), (1, 0), (1, 1)]:
    if a and b: log.append((a, b)); log.append("both")  # |if

assert log == [(1, 1), "both"]
