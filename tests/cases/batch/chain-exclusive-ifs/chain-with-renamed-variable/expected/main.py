def describe(speed):
    phase = "idle"
    if speed > 0:
        phase = "running"
    trace = []
    if phase == "idle":
        trace.append("idle")
    elif phase == "running":
        trace.append("running")
    return trace


assert describe(0) == ["idle"]
assert describe(3) == ["running"]
