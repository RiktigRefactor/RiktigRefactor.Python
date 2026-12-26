def total(prices, first, second):
    before = prices[first]  # [prices[first]]
    prices[second] = 5
    return before + prices[first]


assert total([1, 2], 0, 0) == 6
