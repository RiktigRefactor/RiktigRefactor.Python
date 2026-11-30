import pricing


from pricing import total


def checkout(prices):
    return total(prices)


assert pricing.unrelated() == 2
