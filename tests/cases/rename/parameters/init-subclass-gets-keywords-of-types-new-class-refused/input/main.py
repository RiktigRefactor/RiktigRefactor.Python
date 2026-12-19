import types


class Base:
    def __init_subclass__(cls, flag=0, **kw):  # |flag
        cls.flag = flag


C = types.new_class("C", (Base,), {"flag": 4})
assert C.flag == 4
