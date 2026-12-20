import lib


class NS:
    @staticmethod
    def f(x):
        return -x


for name in ["lib"]:
    globals()[name] = NS
print(lib.f(x=1))
assert lib.f(x=1) == -1
