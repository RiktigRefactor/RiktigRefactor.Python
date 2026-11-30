def describe(speed):
    state = "idle"
    if speed > 0:
        state = "running"
    trace = []
    if state == "idle":
        trace.append("idle")
    elif state == "running":
        trace.append("running")
    return trace


assert describe(0) == ["idle"]
assert describe(3) == ["running"]
