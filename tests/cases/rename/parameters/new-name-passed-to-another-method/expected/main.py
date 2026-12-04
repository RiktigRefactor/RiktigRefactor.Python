class D:
    def other(self, zz):
        return zz


class C:
    def m(self, zz=5):
        return zz


print(C().m(3), D().other(zz=2))
assert (C().m(3), D().other(zz=2)) == (3, 2)
