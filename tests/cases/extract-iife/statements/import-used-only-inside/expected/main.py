def root(n):
    def _extracted1(n):
        import math

        r = math.sqrt(n)
        return math, r
    math, r = _extracted1(n)
    return r


assert root(16) == 4
