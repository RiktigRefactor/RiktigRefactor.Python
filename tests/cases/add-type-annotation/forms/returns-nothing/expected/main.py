LINES = []


def log(line) -> None:
    if not line:
        return
    LINES.append(line)


log("a")
log("")
assert LINES == ["a"]
