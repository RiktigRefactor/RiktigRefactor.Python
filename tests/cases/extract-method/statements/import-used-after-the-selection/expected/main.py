def extracted(n):
    import math

    r = math.isqrt(n)
    return math, r

def root(n):
    math, r = extracted(n)
    return r + math.isqrt(1)


assert root(16) == 5
