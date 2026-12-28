import dataclasses


@dataclasses.dataclass
class Point:
    x: int
    unit = "cm"  # |unit


assert repr(Point(1)) == "Point(x=1)"
