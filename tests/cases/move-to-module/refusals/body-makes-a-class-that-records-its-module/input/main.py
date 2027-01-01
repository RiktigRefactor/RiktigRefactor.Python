import pickle
from collections import namedtuple

import shapes


def make_point():  # |make_point
    return namedtuple("Point", "x y")


Point = make_point()
assert pickle.loads(pickle.dumps(Point(1, 2))) == Point(1, 2)
