log = []


def record(n):
    if n > 0:  # |if
        log.append("positive")
        log.append("done")
    elif n < 0:
        log.append("negative")
        log.append("done")


for n in (1, 0, -1):
    record(n)
assert log == ["positive", "done", "negative", "done"]
