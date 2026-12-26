def report(prices):
    unit = sum(prices)
    first = unit
    size = 0
    size += 2 * 3
    return first, unit, size


assert report([5, 7]) == (12, 12, 6)
