def report(prices):
    first = sum(prices)  # [sum(prices)]
    prices[0] = 0
    return first, sum(prices)


assert report([5, 7]) == (12, 7)
