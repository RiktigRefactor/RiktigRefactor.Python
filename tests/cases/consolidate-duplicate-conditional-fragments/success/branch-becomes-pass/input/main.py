log = []


def record(flag):
    if flag:  # |if
        log.append("done")
    else:
        log.append("before")
        log.append("done")


record(True)
record(False)
assert log == ["done", "before", "done"]
