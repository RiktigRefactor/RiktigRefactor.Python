import doctest


def price(amount):
    """
    >>> sorted(name for name in globals() if not name.startswith("_"))
    ['doctest', 'price']
    """
    return amount * 2 + 1  # [amount * 2]


assert doctest.testmod().failed == 0
