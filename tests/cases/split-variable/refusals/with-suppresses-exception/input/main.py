import contextlib


def f(fail):
    state = "start"
    with contextlib.suppress(ValueError):
        state = "running"  # |state
        if fail:
            raise ValueError
        state = "done"
    return state


assert f(True) == "running"
assert f(False) == "done"
