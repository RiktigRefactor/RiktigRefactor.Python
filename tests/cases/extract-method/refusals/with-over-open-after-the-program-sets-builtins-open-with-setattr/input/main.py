import builtins
import contextlib

setattr(builtins, "open", lambda path: contextlib.suppress(KeyError))


def fails():
    raise KeyError("fails")


def last_step(path):
    step = "none"
    with open(path):
        # [
        step = "started"
        fails()
        # ]
    return step


assert last_step(__file__) == "started"
