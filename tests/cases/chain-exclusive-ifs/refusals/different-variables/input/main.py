def steps():
    a = 1
    b = 1
    trace = []
    if a == 1:  # |if
        trace.append("a")
    if b == 1:
        trace.append("b")
    return trace


assert steps() == ["a", "b"]
