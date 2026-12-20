def run():
    x = "old"
    try:
        raise ExceptionGroup("group", [ValueError(), TypeError()])
    except* ValueError:
        pass
    except* TypeError:
        def _extracted1():
            x = "new"
            x = x.upper()
            return x
        x = _extracted1()
    return x


assert run() == "NEW"
