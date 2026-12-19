class D:
    def other(self, zz):
        return zz


class C:
    def m(self, qq=5):  # |qq
        return qq


assert (C().m(3), D().other(zz=2)) == (3, 2)
