def staticmethod(function):
    return "replaced"


class Source:
    @staticmethod
    def get():  # |get
        return 1

    UNITS = 2
