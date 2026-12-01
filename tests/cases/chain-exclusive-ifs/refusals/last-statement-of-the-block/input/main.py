def steps():
    a = 1
    trace = []
    if a == 1:  # |if
        trace.append(1)
    return trace


assert steps() == [1]
