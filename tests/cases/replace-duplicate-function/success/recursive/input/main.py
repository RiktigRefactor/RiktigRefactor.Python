def count(n):
    return 0 if n == 0 else 1 + count(n - 1)


def length(n):  # |length
    return 0 if n == 0 else 1 + length(n - 1)


assert length(3) == 3
