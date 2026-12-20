class Target:
    OTHER = 1


class Source:
    LIMIT = 1  # |LIMIT
    UNITS = 2


def get[Target](value: Target):
    return Source.LIMIT


assert get(1) == 1
print(get(1))
