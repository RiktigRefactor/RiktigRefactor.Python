def find(items, wanted):
    log = []
    for item in items:
        if item == wanted:
            if item > 2:  # |if
                log.append("large")
                break
            else:
                break
    else:
        log.append("none")
    return log


assert find([1, 5], 5) == ["large"]
assert find([1, 5], 1) == []
assert find([1, 5], 7) == ["none"]
