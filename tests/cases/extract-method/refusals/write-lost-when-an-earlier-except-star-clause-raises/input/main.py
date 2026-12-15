seen = []


def run(divisor):
    x = "old"
    try:
        raise ExceptionGroup("group", [ValueError(), TypeError()])
    except* ValueError:
        # [
        x = "new"
        ratio = 1 // divisor
        # ]
    except* TypeError:
        seen.append(x)


try:
    run(0)
except* ZeroDivisionError:
    pass
assert seen == ["new"]
