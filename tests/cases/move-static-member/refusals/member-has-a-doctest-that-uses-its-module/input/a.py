def helper(x):
    return x * 2


class Source:
    K = 1

    @staticmethod
    def f(x):  # |f
        """Doc.

        >>> helper(2)
        4
        """
        return x
