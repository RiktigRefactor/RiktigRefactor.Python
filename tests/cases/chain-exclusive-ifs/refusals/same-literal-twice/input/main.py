def steps():
    state = "a"
    trace = []
    if state == "a":  # |if
        trace.append(1)
    if "a" == state:
        trace.append(2)
    return trace


assert steps() == [1, 2]
