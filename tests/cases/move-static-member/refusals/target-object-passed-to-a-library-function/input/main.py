import fractions


class T:
    OTHER = 0

    def __float__(self):
        return 0.5


class Half:
    OTHER = 0

    @staticmethod
    def as_integer_ratio():  # |as_integer_ratio
        return (1, 2)


def to_fraction(value):
    try:
        return fractions.Fraction(value)
    except TypeError:
        return None


assert to_fraction(T()) is None
