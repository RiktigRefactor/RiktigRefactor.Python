import copy


class P:
    def __new__(cls, x=0):  # |x
        o = super().__new__(cls)
        o.x = x
        return o

    def __getnewargs_ex__(self):
        return (), {"x": self.x}


assert copy.copy(P(9)).x == 9
