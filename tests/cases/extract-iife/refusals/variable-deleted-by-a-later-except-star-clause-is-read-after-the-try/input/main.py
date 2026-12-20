seen = []


def run():
    x = 1
    try:
        raise ExceptionGroup("group", [ValueError(), TypeError()])
    except* ValueError:
        pass
    except* TypeError:
        del x
    # [
    seen.append("after")
    seen.append(x)
    # ]


try:
    run()
except NameError:
    pass
assert seen == ["after"]
