def name():
    points = 2
    trace = []
    if points == 0:
        trace.append("Love")
    elif points == 1:
        trace.append("Fifteen")
    elif points == 2:
        trace.append("Thirty")
    if points == 3:
        trace.append("Forty")
    return trace


assert name() == ["Thirty"]
