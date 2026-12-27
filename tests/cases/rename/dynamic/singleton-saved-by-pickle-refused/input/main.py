import pickle


class Missing:
    def __reduce__(self):
        return "MISSING"


MISSING = Missing()  # |MISSING

assert pickle.loads(pickle.dumps(MISSING)) is MISSING
