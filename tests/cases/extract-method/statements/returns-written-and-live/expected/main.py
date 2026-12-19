def extracted(a):
    a += 1
    b = a * 2
    return a, b

def step(a, b):
    a, b = extracted(a)
    return a, b


assert step(1, 0) == (2, 4)
