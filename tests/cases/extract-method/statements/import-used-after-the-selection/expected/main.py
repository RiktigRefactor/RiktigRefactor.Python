def extracted(n):
    import math

    r = math.sqrt(n)
    return math, r

def root(n):
    math, r = extracted(n)
    return r + math.sqrt(1)


assert root(16) == 5
