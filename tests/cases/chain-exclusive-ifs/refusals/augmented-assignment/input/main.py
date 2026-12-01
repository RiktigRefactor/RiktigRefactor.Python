def steps():
    count = 0
    count += 1
    trace = []
    if count == 0:  # |if
        trace.append("zero")
    if count == 1:
        trace.append("one")
    return trace


assert steps() == ["one"]
