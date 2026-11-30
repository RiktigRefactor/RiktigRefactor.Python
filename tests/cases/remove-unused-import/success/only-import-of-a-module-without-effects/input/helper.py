"""Arithmetic helpers."""

import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import registry

FACTOR = 3
NAMES = ("double", "triple")


class Point:
    origin: tuple[int, int] = (0, 0)

    def moved(self, by: int | None = None) -> "Point":
        return self


def triple(value: int, factor: int = FACTOR) -> int:
    return json.loads(json.dumps(value * factor))
