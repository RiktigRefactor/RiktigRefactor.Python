class Target:
    OTHER = 1


class Source:
    @staticmethod
    def names():  # |names
        return (lambda __size: 1).__code__.co_varnames

    UNITS = 2


assert Source.names() == ("_Source__size",)
print(Source.names())
