from .pricing import RATE


def total(prices):  # |total
    return sum(prices)


def bill():
    return total([1, 2])


assert RATE == 3
