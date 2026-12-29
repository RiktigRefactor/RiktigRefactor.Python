from dataclasses import dataclass
from typing import ClassVar


@dataclass
class Point:
    x: int
    y: int = 2  # |y


assert repr(Point(1)) == "Point(x=1, y=2)"
