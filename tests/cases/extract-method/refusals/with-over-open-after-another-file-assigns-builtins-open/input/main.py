import patches  # noqa: F401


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
