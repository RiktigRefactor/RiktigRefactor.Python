def f(x):
    """Doc."""
    if x is None:
        pass
    else:
        pass
    return x


assert f(1) == 1
assert f.__doc__ == "Doc."
