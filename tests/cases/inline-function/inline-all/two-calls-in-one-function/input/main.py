def double(number):
    return number * 2


def both(a, b):
    x = double(a)  # |double
    y = double(b)
    return x + y


assert both(1, 2) == 6
