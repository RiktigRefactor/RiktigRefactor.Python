def join(b, a):
    return a, b


def call(n):
    return join(a=(n := n + 1), b=n), join(a=[n := 7 for _ in "x"], b=n)


assert call(1) == ((2, 2), ([7], 7))
