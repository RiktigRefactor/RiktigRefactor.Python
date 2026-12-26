def update(prices, more):
    before = len(prices)  # [len(prices)]
    more += (2,)
    return before, len(prices)


prices = [1]
assert update(prices, prices) == (1, 2)
