RATE = 3


def total(prices):
    result = 0
    for price in prices:
        result += price * RATE  # [RATE]
    return result


assert total([1, 2]) == 9
