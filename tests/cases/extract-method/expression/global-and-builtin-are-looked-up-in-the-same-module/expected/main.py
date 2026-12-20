FACTOR = 3


def scaled(value):
    return abs(value) * FACTOR

def scale(values):
    return [scaled(value) for value in values]


assert scale([-1, 2]) == [3, 6]
FACTOR = 10
assert scale([-1]) == [10]
