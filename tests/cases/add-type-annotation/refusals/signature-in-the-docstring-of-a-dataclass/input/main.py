import dataclasses


@dataclasses.dataclass(init=False)
class Point:
    x: int

    def __init__(self, x):  # |x
        self.x = x


assert Point.__doc__ == "Point(x)"
assert Point(1).x == 1
