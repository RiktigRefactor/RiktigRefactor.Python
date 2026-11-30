from lib import clamp


def limit(x):
    return clamp(x, 0, 10)  # |clamp


assert limit(12) == 10
assert limit(-1) == 0
