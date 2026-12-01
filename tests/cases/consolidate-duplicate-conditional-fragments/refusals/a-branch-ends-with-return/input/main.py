log = []


def record(flag):
    if flag:  # |if
        log.append("done")
    else:
        return
    log.append("after")


record(True)
record(False)
assert log == ["done", "after"]
