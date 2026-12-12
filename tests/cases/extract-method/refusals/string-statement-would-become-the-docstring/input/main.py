def price(amount):
    total = amount * 2
    # [
    """Adds the fee: the new function would have this docstring."""
    total += 1
    # ]
    return total


assert price(4) == 9
