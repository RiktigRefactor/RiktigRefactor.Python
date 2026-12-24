import typing
from collections.abc import Sequence


def tag(text: Sequence[str]):
    marker = "*"
    return marker + text


assert tag("a") == "*a"
