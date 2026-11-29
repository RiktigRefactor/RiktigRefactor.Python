def sign(x):
    if x > 0:
        return 1
    elif x < 0:  # [x < 0]
        return -1
    return 0


assert sign(-3) == -1
