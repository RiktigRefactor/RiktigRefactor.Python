def below(value, limit):
    return value < limit


def count():
    n = 0
    while below(n, 3):  # |below
        n += 1
    return n


assert count() == 3
