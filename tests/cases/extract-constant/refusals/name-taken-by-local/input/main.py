def total(prices):
    LIMIT = 5
    return sum(prices) + LIMIT + 10  # [10]


assert total([1]) == 16
