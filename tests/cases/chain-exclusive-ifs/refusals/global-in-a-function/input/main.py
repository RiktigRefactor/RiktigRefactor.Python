state = 1


def steps():
    trace = []
    if state == 1:  # |if
        trace.append(1)
    if state == 2:
        trace.append(2)
    return trace


assert steps() == [1]
