from ._override import override
from .base import Price


class Rounded(Price):
    def total(self):  # |total
        return 2
