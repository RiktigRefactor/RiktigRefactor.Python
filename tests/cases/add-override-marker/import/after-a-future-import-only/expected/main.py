from __future__ import annotations

from typing import override


class Rounded(Exception):
    @override
    def __str__(self):
        return "2"


assert str(Rounded()) == "2"
