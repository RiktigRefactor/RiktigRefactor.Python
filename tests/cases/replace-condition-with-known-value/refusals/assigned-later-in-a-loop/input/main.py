def f(x):
    seen = []
    if x is None:
        for y in (1, 2):
            seen.append(x is None)  # [x is None]
            x = y
    return seen


assert f(None) == [True, False]
