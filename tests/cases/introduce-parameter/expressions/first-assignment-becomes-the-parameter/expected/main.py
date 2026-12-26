def total(price, count, tax):
    """The price of all."""
    return price * count * tax


assert total(8, 2, 1.25) == 20
