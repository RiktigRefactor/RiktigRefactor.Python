def run():
    x = "old"
    try:
        raise ExceptionGroup("group", [ValueError(), TypeError()])
    except* ValueError:
        pass
    except* TypeError:
        # [
        x = "new"
        x = x.upper()
        # ]
    return x


assert run() == "NEW"
