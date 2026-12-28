import pickle

double = lambda number: number * 2  # |double
double.__qualname__ = "double"

assert pickle.loads(pickle.dumps(double))(3) == 6
