mode = None


def change():
    global mode
    mode = 1


def f():
    if mode is None:
        change()
        return mode is None  # [mode is None]
    return None


assert f() is False
