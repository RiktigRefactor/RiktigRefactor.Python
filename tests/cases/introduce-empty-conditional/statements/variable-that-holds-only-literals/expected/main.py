def describe(speed):
    state = "idle"
    is_late = speed is None
    if speed:
        state = "running"
    # Says it.
    if not is_late and state != "idle":
        pass
    else:
        pass
    print(state, is_late)
    return state


assert describe(3) == "running"
assert describe(0) == "idle"
