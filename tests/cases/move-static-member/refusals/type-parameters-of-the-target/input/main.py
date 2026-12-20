T = "global"


class Target[T]:
    OTHER = 1


class Source:
    @staticmethod
    def get():  # |get
        return T

    UNITS = 2


assert Source.get() == "global"
print(Source.get())
