import pickle
from collections import namedtuple

import shapes
from shapes import make_point

shapes.Point = make_point()
assert pickle.loads(pickle.dumps(shapes.Point(1, 2))) == shapes.Point(1, 2)
