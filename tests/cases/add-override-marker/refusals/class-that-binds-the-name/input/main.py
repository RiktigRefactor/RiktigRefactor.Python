from _override import override


class Rounded(Exception):
    override = len

    def __str__(self):  # |__str__
        return "2"


assert str(Rounded()) == "2"
