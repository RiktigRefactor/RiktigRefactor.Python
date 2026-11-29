def scale(x):
    return x * 2


def grow(x):
    return scale(x + 1)  # [x + 1]


assert grow(1) == 4
