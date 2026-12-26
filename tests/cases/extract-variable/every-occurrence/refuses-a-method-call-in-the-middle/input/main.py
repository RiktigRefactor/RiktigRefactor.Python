def report(prices):
    first = sum(prices)  # [sum(prices)]
    prices.append(1)
    return first, sum(prices)


assert report([5, 7]) == (12, 13)
