try:
    import pricing
except ImportError:
    pricing = None


def total(prices):  # |total
    return sum(prices)


assert total([1, 2]) == 3
assert pricing is None
