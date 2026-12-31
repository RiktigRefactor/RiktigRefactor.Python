import pickle


class Marker:
    def __reduce__(self):
        return "MISSING"


# [
MISSING = Marker()
saved = pickle.dumps(MISSING)
# ]
assert pickle.loads(saved) is MISSING
