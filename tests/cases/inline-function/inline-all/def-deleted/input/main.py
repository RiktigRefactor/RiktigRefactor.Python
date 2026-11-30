def double(number):
    return number * 2


def first(a):
    return double(a)  # |double


def second(b):
    x = double(b) + 1
    return x


assert first(2) == 4
assert second(2) == 5
