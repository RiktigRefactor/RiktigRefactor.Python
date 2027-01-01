import pickle

import shapes
from shapes import make_point


def define_point():
    shapes.Point = make_point()  # |make_point


define_point()
assert pickle.loads(pickle.dumps(shapes.Point(1, 2))) == shapes.Point(1, 2)
