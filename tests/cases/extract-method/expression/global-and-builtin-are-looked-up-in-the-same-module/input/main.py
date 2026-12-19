FACTOR = 3


def scale(values):
    return [abs(value) * FACTOR for value in values]  # [abs(value) * FACTOR]


assert scale([-1, 2]) == [3, 6]
FACTOR = 10
assert scale([-1]) == [10]
