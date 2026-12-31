from fancy_prices import FancyMeta
from _override import override


class Rounded(metaclass=FancyMeta):
    def __str__(self):  # |__str__
        return "2"


assert str(Rounded()) == "2"
