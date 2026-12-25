def f(state):
    if state != "a":
        return state == "b"  # [state == "b"]
    return None


assert f("c") is False
