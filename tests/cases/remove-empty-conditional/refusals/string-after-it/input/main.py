def use(kind):
    if kind is None:  # |if
        pass
    "not the docstring"


assert use(None) is None
assert use.__doc__ is None
