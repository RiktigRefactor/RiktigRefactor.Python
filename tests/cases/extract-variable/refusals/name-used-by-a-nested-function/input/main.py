limit = 100


def check(x):
    def within():
        return x < limit

    lowered = x - 10  # [x - 10]
    return within(), lowered


assert check(3) == (True, -7)
