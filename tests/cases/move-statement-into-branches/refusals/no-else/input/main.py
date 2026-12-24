log = []


def record(flag):
    if flag:
        log.append("flag")
    log.append("done")  # |log


record(True)
record(False)
assert log == ["flag", "done", "done"]
