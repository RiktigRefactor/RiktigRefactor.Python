class Target:
    OTHER = 1


class Source:
    LIMIT = 1  # |LIMIT
    UNITS = 2


def get():
    try:
        return Source.LIMIT
    except NameError:
        return "deleted"


print(get())
del Source
assert get() == "deleted"
