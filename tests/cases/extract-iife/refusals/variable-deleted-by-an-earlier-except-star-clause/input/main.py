seen = []


def run():
    x = 1
    try:
        raise ExceptionGroup("group", [ValueError(), TypeError()])
    except* ValueError:
        del x
    except* TypeError:
        # [
        seen.append("second clause")
        seen.append(x)
        # ]


try:
    run()
except* NameError:
    pass
assert seen == ["second clause"]
