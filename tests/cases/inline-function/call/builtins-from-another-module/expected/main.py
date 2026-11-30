from lib import clamp


def limit(x):
    value = x
    low = 0
    high = 10
    return max(low, min(value, high))


assert limit(12) == 10
assert limit(-1) == 0
