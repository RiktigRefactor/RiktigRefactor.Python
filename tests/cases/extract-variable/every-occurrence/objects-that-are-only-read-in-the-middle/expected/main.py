import math


def report(prices):
    unit = sum(prices)
    first = unit
    copy = prices[:]
    copy.append(math.floor(1.5) + prices.count(5))
    return first, unit


assert report([5, 7]) == (12, 12)
