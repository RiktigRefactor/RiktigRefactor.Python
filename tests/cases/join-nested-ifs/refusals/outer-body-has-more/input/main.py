def check(a, b):
    log = []
    if a:  # |if
        if b:
            log.append("b")
        log.append("a")
    return log


assert check(1, 1) == ["b", "a"]
assert check(1, 0) == ["a"]
assert check(0, 1) == []
