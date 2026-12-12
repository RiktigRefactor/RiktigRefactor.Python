def price(amount):
    total = amount * 2
    # [
    """>>> price(1)
    3
    """
    total += 1
    # ]
    return total


assert price(4) == 9
