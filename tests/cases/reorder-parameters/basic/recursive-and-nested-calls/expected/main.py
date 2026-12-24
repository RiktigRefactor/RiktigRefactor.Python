def subtract(b, a):
    if b == 0:
        return a
    return subtract(a=subtract(0, a) - 1, b=b - 1)


assert subtract(3, 10) == 7
assert subtract(a=subtract(1, 9), b=subtract(1, 3)) == 6
assert subtract(subtract(1, 3), 9) == 7
