def f(speed):
    count = 0
    if speed:
        count = 3
    if count:
        return count  # [count]
    return None


assert f(1) == 3
