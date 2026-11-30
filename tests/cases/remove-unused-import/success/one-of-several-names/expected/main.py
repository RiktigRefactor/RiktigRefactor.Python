from dataclasses import dataclass


@dataclass
class Point:
    x: int


assert Point(1).x == 1
