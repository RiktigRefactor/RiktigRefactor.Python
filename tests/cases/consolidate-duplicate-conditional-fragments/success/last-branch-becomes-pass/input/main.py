log = []


def record(flag):
    if flag:  # |if
        log.append("before")
        log.append("done")
    else:
        log.append("done")


record(True)
record(False)
assert log == ["before", "done", "done"]
