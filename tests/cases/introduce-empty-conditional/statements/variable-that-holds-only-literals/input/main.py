def describe(speed):
    state = "idle"
    is_late = speed is None
    if speed:
        state = "running"
    # Says it.
    print(state, is_late)  # |print
    return state


assert describe(3) == "running"
assert describe(0) == "idle"
