def pick(flag):
    level = None
    if flag:
        level = -1
    trace = []
    if None == level:  # |if
        trace.append("none")
    if -1 == level:
        trace.append("minus one")
    return trace


assert pick(False) == ["none"]
assert pick(True) == ["minus one"]
