def extracted(limit):
    return limit * 2

def count_up(limit):
    n = 0
    while n < extracted(limit):
        n += 1
    return n


assert count_up(2) == 4
