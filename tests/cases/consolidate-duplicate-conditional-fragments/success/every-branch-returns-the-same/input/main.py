def total(prices, discount):
    result = sum(prices)
    if discount:  # |if
        result = result * 0.5
        return round(result, 2)
    else:
        return round(result, 2)


assert total([1, 2], True) == 1.5
assert total([1, 2], False) == 3
