import sys

loaded = sys.modules


class Rounded(Exception):
    def __str__(self):  # |__str__
        return "2"


assert str(Rounded()) == "2" and "typing" not in loaded.keys()
