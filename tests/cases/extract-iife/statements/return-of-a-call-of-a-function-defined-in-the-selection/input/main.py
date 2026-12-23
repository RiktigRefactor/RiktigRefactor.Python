def total(prices, rate):
    # [
    def taxed(price, rate):
        return price * rate

    if not prices:
        return 0
    return sum(taxed(price, rate) for price in prices)
    # ]


assert total([1, 2], 2) == 6
assert total([], 2) == 0
