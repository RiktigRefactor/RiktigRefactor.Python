import copy


class P:
    def __init__(self, x=0):
        self.x = x

    def __replace__(self, x=0):  # |x
        return P(x)


changes = {"x": 2}
assert copy.replace(P(1), **changes).x == 2
