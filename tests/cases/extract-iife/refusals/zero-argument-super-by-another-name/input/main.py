import builtins


class A:
    def m(self):
        return "A.m"


class B(A):
    def m(self):
        me = __class__
        return builtins.super().m(), me.__name__  # [builtins.super().m()]


assert B().m() == ("A.m", "B")
