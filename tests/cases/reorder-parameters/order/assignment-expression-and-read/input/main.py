def join(a, b):  # |join
    return a, b


def call(n):
    return join(n := n + 1, n), join([n := 7 for _ in "x"], n)


assert call(1) == ((2, 2), ([7], 7))
