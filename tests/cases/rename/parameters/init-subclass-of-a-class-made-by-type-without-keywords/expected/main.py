class Base:
    def __init_subclass__(cls, mode=0, **kw):
        cls.flag = mode


C = type("C", (Base,), {})
assert C.flag == 0
