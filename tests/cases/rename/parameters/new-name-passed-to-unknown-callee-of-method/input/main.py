class C:
    def m(self, qq=5):  # |qq
        return qq


def call(g):
    try:
        return g(zz=1)
    except TypeError:
        return 'no zz'


print(call(C().m))
assert call(C().m) == 'no zz'
