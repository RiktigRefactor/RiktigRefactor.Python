def join(a, b=2, c=3, /):  # |join
    return a, b, c


assert join(1, 5) == (1, 5, 3)
