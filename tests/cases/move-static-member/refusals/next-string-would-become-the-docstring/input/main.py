class Target:
    OTHER = 1


class Source:
    LIMIT = 1  # |LIMIT
    "not a docstring"
    UNITS = 2


assert Source.__doc__ is None
print(Source.LIMIT)
