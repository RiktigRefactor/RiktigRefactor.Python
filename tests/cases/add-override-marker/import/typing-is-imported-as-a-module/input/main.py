import typing as t


class Rounded(Exception):
    def __str__(self):  # |__str__
        return t.cast(str, "2")


assert str(Rounded()) == "2"
