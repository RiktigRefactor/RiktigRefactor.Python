def f(x):
    """Doc."""  # |"""Doc
    return x


assert f(1) == 1
assert f.__doc__ == "Doc."
