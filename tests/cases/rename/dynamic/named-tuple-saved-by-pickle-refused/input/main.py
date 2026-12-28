import pickle
from collections import namedtuple

Point = namedtuple("Point", "x y")  # |Point

assert pickle.loads(pickle.dumps(Point(1, 2))) == (1, 2)
