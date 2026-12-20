def extracted():
    x = "new"
    x = x.upper()
    return x

def run():
    x = "old"
    try:
        raise ExceptionGroup("group", [ValueError(), TypeError()])
    except* ValueError:
        pass
    except* TypeError:
        x = extracted()
    return x


assert run() == "NEW"
