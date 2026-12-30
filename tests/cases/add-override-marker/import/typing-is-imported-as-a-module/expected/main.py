import typing as t


class Rounded(Exception):
    @t.override
    def __str__(self):
        return t.cast(str, "2")


assert str(Rounded()) == "2"
