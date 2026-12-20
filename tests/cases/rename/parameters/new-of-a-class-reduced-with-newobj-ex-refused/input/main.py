import copy
import copyreg


class Q:
    def __new__(cls, n=0):  # |n
        o = super().__new__(cls)
        o.n = n
        return o

    def __reduce__(self):
        return (copyreg.__newobj_ex__, (Q, (), {"n": 5}))


assert copy.copy(Q()).n == 5
