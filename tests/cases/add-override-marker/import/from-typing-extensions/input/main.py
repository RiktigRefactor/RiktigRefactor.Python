import typing


class Rounded(Exception):
    def __str__(self):  # |__str__
        return typing.cast(str, "2")


assert str(Rounded()) == "2"
