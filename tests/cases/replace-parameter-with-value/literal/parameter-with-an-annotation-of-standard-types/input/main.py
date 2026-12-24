import typing
from collections.abc import Sequence


def tag(text: Sequence[str], marker: str | typing.Optional[list[int]] | int):  # |marker
    return marker + text


assert tag("a", "*") == "*a"
