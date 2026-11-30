def describe():
    import json  # |json
    "Not a docstring."
    return describe.__doc__


assert describe() is None
