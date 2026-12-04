class Target:
    OTHER = 1


def try_it(function):
    try:
        return function()
    except NameError:
        return "not yet"


early = try_it(lambda: Source.LIMIT)
assert early == "not yet"


class Source:
    LIMIT = 1  # |LIMIT
    UNITS = 2


print(early, Source.LIMIT)
