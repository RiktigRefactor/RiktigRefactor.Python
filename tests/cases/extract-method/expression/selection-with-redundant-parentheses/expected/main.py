def extracted(a, b):
    return a + b

def area(a, b, c):
    return (extracted(a, b)) * c


assert area(1, 2, 3) == 9
