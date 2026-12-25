def f(x):
    """Doc."""
    return x  # |return


assert f(1) == 1
assert f.__doc__ == "Doc."
