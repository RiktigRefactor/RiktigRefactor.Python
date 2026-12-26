def total(price, count):
    """The price of all."""
    tax = 1.25  # [1.25]
    return price * count * tax


assert total(8, 2) == 20
