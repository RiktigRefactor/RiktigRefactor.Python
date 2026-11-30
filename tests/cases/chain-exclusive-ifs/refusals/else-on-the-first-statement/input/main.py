def steps(flag):
    state = 1
    if flag:
        state = 2
    trace = []
    if state == 1:  # |if
        trace.append(1)
    else:
        trace.append("not one")
    if state == 2:
        trace.append(2)
    return trace


assert steps(False) == [1]
assert steps(True) == ["not one", 2]
