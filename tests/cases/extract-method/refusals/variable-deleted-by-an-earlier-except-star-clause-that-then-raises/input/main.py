seen = []


def run():
    x = 1
    try:
        raise ExceptionGroup("group", [ValueError(), TypeError()])
    except* ValueError:
        x = 2
        del x
        raise KeyError
    except* TypeError:
        # [
        seen.append("second clause")
        seen.append(x)
        # ]


try:
    run()
except* NameError:
    pass
except* KeyError:
    pass
assert seen == ["second clause"]
