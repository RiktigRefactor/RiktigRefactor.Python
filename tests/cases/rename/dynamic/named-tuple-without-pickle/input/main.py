from collections import namedtuple

Point = namedtuple("Point", "x y")  # |Point

assert Point(1, 2).y == 2
