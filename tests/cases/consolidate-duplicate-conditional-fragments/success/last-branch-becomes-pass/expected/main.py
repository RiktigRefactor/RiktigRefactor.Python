log = []


def record(flag):
    if flag:
        log.append("before")
    else:
        pass
    log.append("done")


record(True)
record(False)
assert log == ["before", "done", "done"]
