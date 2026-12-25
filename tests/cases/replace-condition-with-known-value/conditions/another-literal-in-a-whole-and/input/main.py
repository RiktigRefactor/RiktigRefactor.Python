def f(speed):
    state = "idle"
    if speed > 0:
        state = "running"
    log = []
    if state == "idle":
        if state != "idle" and state != "running":  # [state != "idle" and state != "running"]
            log.append("odd")
        else:
            log.append("idle")
    return log


assert f(0) == ["idle"]
assert f(1) == []
