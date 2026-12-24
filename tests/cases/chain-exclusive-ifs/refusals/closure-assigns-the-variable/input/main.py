def steps():
    state = 1

    def advance():
        nonlocal state
        state = 2

    trace = []
    if state == 1:  # |if
        trace.append(1)
        advance()
    if state == 2:
        trace.append(2)
    return trace


assert steps() == [1, 2]
