class Point:
    def __init__(self, x, y):
        self.x = x
        self.y = y


def scaled(point, factor):
    return Point(point.x * factor, point.y * factor)


def f(text):
    def _extracted1(text):
        words = text.split()
        numbers = [int(word) for word in words]
        point = scaled(Point(*numbers), 2)
        total = point.x + point.y
        return words, numbers, point, total
    words, numbers, point, total = _extracted1(text)
    return total


assert f("1 2") == 6
