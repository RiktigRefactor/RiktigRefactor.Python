import math


def report(prices):
    first = sum(prices)  # [sum(prices)]
    copy = list(prices)
    copy.append(math.floor(1.5) + prices.count(5))
    return first, sum(prices)


assert report([5, 7]) == (12, 12)
