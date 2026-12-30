from rates import *


class Rounded(Exception):
    def __str__(self):  # |__str__
        return "2"


assert str(Rounded()) == "2" and count == 1
