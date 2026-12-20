from kit.parts import area as _area

__all__ = ["Square", "Circle", "perimeter", "corners", "count"]
corners = 4
count = 2


def perimeter(side):
    return corners * side


class Square:
    def __init__(self, side):
        self.side = side

    def grow(self, by):
        return type(self)(self.side + by)

    def area(self):
        return _area(self.side, self.side)


class Circle(Square):
    def area(self):
        return 3 * _area(self.side, self.side)
