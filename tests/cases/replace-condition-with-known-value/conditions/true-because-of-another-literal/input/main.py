def f(speed):
    state = "idle"
    if speed > 0:
        state = "running"
    if state == "idle":
        return state != "running"  # [state != "running"]
    return None


assert f(0) is True
assert f(1) is None
