RATE = 2


def unrelated():
    return RATE


def total(prices):
    return sum(prices) if prices else total([0])
