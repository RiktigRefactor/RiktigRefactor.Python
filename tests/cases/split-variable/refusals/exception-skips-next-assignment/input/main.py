def f(fail):
    state = "start"
    try:
        state = "running"  # |state
        if fail:
            raise ValueError
        state = "done"
    except ValueError:
        pass
    return state


assert f(True) == "running"
assert f(False) == "done"
