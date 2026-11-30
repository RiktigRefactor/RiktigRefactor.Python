log = []


def record(n):
    if n > 0:
        log.append("positive")
    elif n < 0:
        log.append("negative")
    log.append("done")  # |log


for n in (1, 0, -1):
    record(n)
assert log == ["positive", "done", "done", "negative", "done"]
