def pick(flag, other):
    choice = 1
    if flag:
        choice = 2
    trace = []
    if choice == 1:  # |if
        if other:
            trace.append("other")
        trace.append("one")
    if choice == 2:
        trace.append("two")
    return trace


assert pick(False, True) == ["other", "one"]
assert pick(True, True) == ["two"]
