def f(x):
    if x is None:
        if x is not None and (yield):  # [x is not None and (yield)]
            pass


assert list(f(None)) == []
