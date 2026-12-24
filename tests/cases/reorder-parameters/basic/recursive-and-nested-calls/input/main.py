def subtract(a, b):  # |subtract
    if b == 0:
        return a
    return subtract(subtract(a, 0) - 1, b - 1)


assert subtract(10, 3) == 7
assert subtract(subtract(9, 1), subtract(3, 1)) == 6
assert subtract(9, subtract(3, 1)) == 7
