class Target:
    OTHER = 1


def get():
    try:
        return Source.LIMIT
    except NameError:
        return "not yet"


early = get()
assert early == "not yet"


class Source:
    LIMIT = 1  # |LIMIT
    UNITS = 2


print(early, get())
