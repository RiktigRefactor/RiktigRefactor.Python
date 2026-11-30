def sign(x):
    if x < 0:
        return -1
    return 1


def run(n):
    return sign(n)  # |sign


assert run(-3) == -1
