def override(method):
    return staticmethod(method)


class Rounded(Exception):
    @override
    def __str__():  # |__str__
        return "2"


assert Rounded.__str__() == "2"
