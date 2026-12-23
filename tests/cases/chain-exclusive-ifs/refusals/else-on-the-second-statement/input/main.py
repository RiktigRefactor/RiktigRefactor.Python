def steps(flag):
    state = 1
    if flag:
        state = 2
    trace = []
    if state == 1:  # |if
        trace.append(1)
    if state == 2:
        trace.append(2)
    else:
        trace.append("not two")
    return trace


assert steps(False) == [1, "not two"]
assert steps(True) == [2]
