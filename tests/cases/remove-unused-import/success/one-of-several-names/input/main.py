from dataclasses import dataclass, field  # [field]


@dataclass
class Point:
    x: int


assert Point(1).x == 1
