log = []


def record(flag):
    if flag:  # |if
        log.append("flag")
        log.append("done")


record(True)
record(False)
assert log == ["flag", "done"]
