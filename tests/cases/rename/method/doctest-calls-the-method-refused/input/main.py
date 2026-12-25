import doctest


class Order:
    """
    >>> Order().total()
    3
    """

    def total(self):  # |total
        return 3


assert doctest.testmod().failed == 0
