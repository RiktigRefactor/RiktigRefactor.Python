def update(prices):
    before = len(prices)  # [len(prices)]
    push = prices.append
    push(1)
    return before, len(prices)


assert update([3]) == (1, 2)
