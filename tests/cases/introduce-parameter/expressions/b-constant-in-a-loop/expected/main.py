RATE = 3


def total(prices, tax):
    result = 0
    for price in prices:
        result += price * tax
    return result


assert total([1, 2], RATE) == 9
