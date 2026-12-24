from shapes import Shape


class Line(Shape):
    length = property(lambda self: 99)


assert Line().show() == 3
