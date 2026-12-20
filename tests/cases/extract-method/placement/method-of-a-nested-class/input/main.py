class Shapes:
    class Square:
        def __init__(self, side):
            self.side = side

        def area(self):
            side = self.side
            return side * side  # [side * side]


assert Shapes.Square(3).area() == 9
