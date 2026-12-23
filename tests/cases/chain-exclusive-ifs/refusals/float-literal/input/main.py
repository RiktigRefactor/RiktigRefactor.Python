def steps():
    a = 1
    trace = []
    if a == 1.0:  # |if
        trace.append("float")
    if a == 2:
        trace.append("two")
    return trace


assert steps() == ["float"]
