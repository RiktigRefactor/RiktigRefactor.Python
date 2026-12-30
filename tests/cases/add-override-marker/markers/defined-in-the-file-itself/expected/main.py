try:
    from typing import override
except ImportError:

    def override(method):
        return method


class Rounded(Exception):
    @override
    def __str__(self):
        return "2"


assert str(Rounded()) == "2"
