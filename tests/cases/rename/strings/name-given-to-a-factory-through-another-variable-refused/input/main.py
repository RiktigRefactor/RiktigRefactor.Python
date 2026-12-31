import collections
import pickle

_made = collections.namedtuple("Point", "x")
Point = _made  # |Point

assert pickle.loads(pickle.dumps(Point(1))) == Point(1)
