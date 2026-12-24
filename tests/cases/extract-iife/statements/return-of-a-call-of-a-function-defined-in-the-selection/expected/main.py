def total(prices, rate):
    def _extracted1(prices, rate):
        def taxed(price, rate):
            return price * rate

        if not prices:
            return 0
        return sum(taxed(price, rate) for price in prices)
    return _extracted1(prices, rate)


assert total([1, 2], 2) == 6
assert total([], 2) == 0
