LINES = []


def log(line):  # |log
    if not line:
        return
    LINES.append(line)


log("a")
log("")
assert LINES == ["a"]
