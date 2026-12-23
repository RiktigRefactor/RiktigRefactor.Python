def steps():
    a = 1  # |a
    trace = []
    if a == 2:
        trace.append(2)
    return trace


assert steps() == []
