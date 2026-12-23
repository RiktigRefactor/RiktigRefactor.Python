import pickle


def make():
    def _extracted1():
        class Point:
            pass

        return Point
    return _extracted1()


Point = make()
try:
    pickle.dumps(Point())
except (AttributeError, pickle.PicklingError):
    pickled = False
else:
    pickled = True
assert not pickled
