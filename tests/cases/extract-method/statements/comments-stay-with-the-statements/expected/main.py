def extracted(a):
    b = a * a  # the square
    # then add one
    c = b + 1
    return b, c

def compute(a):
    b, c = extracted(a)
    return c


assert compute(3) == 10
