def report(prices):
    first = sum(prices)  # [sum(prices)]
    size = 0
    size += 2 * 3
    return first, sum(prices), size


assert report([5, 7]) == (12, 12, 6)
