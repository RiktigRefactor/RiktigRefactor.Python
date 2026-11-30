import pricing


def total(prices):  # |total
    return sum(prices) if prices else total([0])


def checkout(prices):
    return total(prices)


assert pricing.unrelated() == 2
