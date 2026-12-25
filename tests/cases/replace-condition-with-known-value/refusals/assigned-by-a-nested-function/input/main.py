def f(x):
    def change():
        nonlocal x
        x = 1

    if x is None:
        change()
        return x is None  # [x is None]
    return None


assert f(None) is False
