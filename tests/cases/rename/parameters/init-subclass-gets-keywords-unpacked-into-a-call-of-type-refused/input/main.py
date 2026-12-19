class Base:
    def __init_subclass__(cls, flag=0, **kw):  # |flag
        cls.flag = flag


options = {"flag": 4}
C = type("C", (Base,), {}, **options)
assert C.flag == 4
