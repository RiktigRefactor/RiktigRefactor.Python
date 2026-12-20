seen = []


def run():
    x = 1
    try:
        raise ExceptionGroup("group", [ValueError()])
    except* ValueError as x:
        pass
    finally:
        # [
        seen.append("finally")
        seen.append(x)
        # ]


try:
    run()
except NameError:
    pass
assert seen == ["finally"]
