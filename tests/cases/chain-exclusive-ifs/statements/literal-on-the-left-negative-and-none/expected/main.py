def pick(flag):
    level = None
    if flag:
        level = -1
    trace = []
    if None == level:
        trace.append("none")
    elif -1 == level:
        trace.append("minus one")
    return trace


assert pick(False) == ["none"]
assert pick(True) == ["minus one"]
