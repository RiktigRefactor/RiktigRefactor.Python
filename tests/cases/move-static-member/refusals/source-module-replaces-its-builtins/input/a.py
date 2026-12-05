__builtins__ = {"max": min, "staticmethod": staticmethod}


class A:
    k0 = 0

    @staticmethod
    def f(a, b):  # |f
        return max(a, b)
