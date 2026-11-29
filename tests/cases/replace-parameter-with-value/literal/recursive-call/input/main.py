def countdown(n, step):  # |step
    if n <= 0:
        return [n]
    return [n] + countdown(n - step, 1)


assert countdown(3, 1) == [3, 2, 1, 0]
