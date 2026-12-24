def describe(speed):
    state = "idle"
    if speed > 0:
        state = "running"
    trace = []
    if state == "idle":  # |if
        trace.append("idle")
    if state == "running":
        trace.append("running")
    return trace


assert describe(0) == ["idle"]
assert describe(3) == ["running"]
