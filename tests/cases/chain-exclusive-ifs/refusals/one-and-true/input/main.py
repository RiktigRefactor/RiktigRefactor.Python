def steps():
    state = 1
    trace = []
    if state == 1:  # |if
        trace.append("one")
    if state == True:
        trace.append("true")
    return trace


assert steps() == ["one", "true"]
