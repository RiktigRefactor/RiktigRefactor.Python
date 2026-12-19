registered = []


def register(function):
    registered.append(function)
    return function


@register
def get():
    try:
        return Source.LIMIT
    except NameError:
        return "not yet"


class Target:
    OTHER = 1


early = [function() for function in registered]
assert early == ["not yet"]


class Source:
    LIMIT = 1  # |LIMIT
    UNITS = 2


print(early, get())
