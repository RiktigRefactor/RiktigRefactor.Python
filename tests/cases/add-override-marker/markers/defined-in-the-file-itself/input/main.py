try:
    from typing import override
except ImportError:

    def override(method):
        return method


class Rounded(Exception):
    def __str__(self):  # |__str__
        return "2"


assert str(Rounded()) == "2"
