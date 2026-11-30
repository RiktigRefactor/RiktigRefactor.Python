def total(prices, discount):
    result = sum(prices)
    if discount:
        result = result * 0.5
    else:
        pass
    return round(result, 2)


assert total([1, 2], True) == 1.5
assert total([1, 2], False) == 3
