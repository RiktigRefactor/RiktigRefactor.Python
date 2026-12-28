from collections import namedtuple

Place = namedtuple("Point", "x y")

assert Place(1, 2).y == 2
