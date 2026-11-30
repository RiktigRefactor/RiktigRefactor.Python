log = []


def run(flag):
    if flag:  # |if
        log.append("flag")
    log.append("done")


run(False)
assert log == ["done"]
