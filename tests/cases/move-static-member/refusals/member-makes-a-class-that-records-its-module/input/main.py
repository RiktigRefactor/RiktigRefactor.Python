import pickle

from a import P

assert pickle.loads(pickle.dumps(P(1, 2))) == P(1, 2)
