import pickle


def make():
    # [
    class Point:
        pass

    return Point
    # ]


Point = make()
try:
    pickle.dumps(Point())
except (AttributeError, pickle.PicklingError):
    pickled = False
else:
    pickled = True
assert not pickled
