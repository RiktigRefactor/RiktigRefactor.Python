def area_of(side):
    return side * side

class Shapes:
    class Square:
        def __init__(self, side):
            self.side = side

        def area(self):
            side = self.side
            return area_of(side)


assert Shapes.Square(3).area() == 9
