import typing
from typing_extensions import override


class Rounded(Exception):
    @override
    def __str__(self):
        return typing.cast(str, "2")


assert str(Rounded()) == "2"
