def f(x):
    if x is None:
        return f"{x is None=}"  # [x is None]
    return None


assert f(None) == "x is None=True"
