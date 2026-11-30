def steps():
    a = 1
    trace = []
    if a < 2:  # |if
        trace.append("small")
    if a == 1:
        trace.append("one")
    return trace


assert steps() == ["small", "one"]
