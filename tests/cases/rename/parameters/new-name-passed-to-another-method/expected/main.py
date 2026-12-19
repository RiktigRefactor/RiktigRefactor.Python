class D:
    def other(self, zz):
        return zz


class C:
    def m(self, zz=5):
        return zz


assert (C().m(3), D().other(zz=2)) == (3, 2)
