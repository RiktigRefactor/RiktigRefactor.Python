limit = 5


def capped(x):
    return min(x, limit)


def outer():
    limit = 100

    def inner(y):
        return capped(y)  # |capped

    return inner(50) + limit


assert outer() == 105
