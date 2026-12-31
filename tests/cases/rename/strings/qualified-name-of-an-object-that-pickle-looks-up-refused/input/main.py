import collections
import pickle


class Reg:  # |Reg
    Point = collections.namedtuple("Point", "x")
    Point.__qualname__ = "Reg.Point"


assert pickle.loads(pickle.dumps(Reg.Point(1))) == Reg.Point(1)
