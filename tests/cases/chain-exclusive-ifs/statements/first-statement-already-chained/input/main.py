def name():
    points = 2
    trace = []
    if points == 0:  # |if
        trace.append("Love")
    elif points == 1:
        trace.append("Fifteen")
    if points == 2:
        trace.append("Thirty")
    if points == 3:
        trace.append("Forty")
    return trace


assert name() == ["Thirty"]
