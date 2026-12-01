def steps():
    a = 1
    trace = []
    if a == 0:
        trace.append(0)
    elif a == 1:  # |elif
        trace.append(1)
    if a == 2:
        trace.append(2)
    return trace


assert steps() == [1]
