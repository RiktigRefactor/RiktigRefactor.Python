lazy import app.pricing


def total(prices):  # |total
    return sum(prices)


def bill():
    return total([1, 2])
