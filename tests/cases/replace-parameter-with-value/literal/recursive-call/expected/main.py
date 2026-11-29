def countdown(n):
    step = 1
    if n <= 0:
        return [n]
    return [n] + countdown(n - step)


assert countdown(3) == [3, 2, 1, 0]
