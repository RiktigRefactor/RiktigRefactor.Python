def steps():
    state = 1
    trace = []
    if state == 1:  # |if
        trace.append(1)
        del state
    if state == 2:
        trace.append(2)
    return trace


try:
    steps()
except UnboundLocalError:
    pass
else:
    raise AssertionError("the second condition reads a deleted variable")
