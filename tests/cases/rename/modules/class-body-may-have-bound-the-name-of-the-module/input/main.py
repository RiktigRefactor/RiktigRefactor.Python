import lib


class NS:
    @staticmethod
    def f(x):
        return -x


class K:
    values = []
    for number in range(2):
        values.append(lib.f(1))
        lib = NS


print(K.values)
assert K.values == [2, -1]
