def subtract(a, b):  # |subtract
    return a - b


assert subtract(5, 3) == 2
subtract = int.__sub__
assert subtract(5, 3) == 2
