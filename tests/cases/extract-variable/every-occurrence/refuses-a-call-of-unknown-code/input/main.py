def report(prices, tell):
    first = len(prices)  # [len(prices)]
    tell("the first")
    return first, len(prices)


prices = [5]
assert report(prices, prices.append) == (1, 2)
